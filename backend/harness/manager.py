"""Harness orchestration: explicit targets, DPAPI journals and reversible file commits."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.config import RuntimeConfig
from backend.protocols.requests import responses_efforts
from backend.providers.registry import validate_provider
from backend.storage import ModelRecord, Storage

from .files import exclusive_lock, read_text, write_text
from .types import (
    Client,
    CodexOptions,
    DshOptions,
    FieldChange,
    FileChange,
    HarnessError,
    Snapshot,
    StoredFile,
)
lazy from . import codex, dsh


class FilePreview(BaseModel):
    path: str
    action: Literal["create", "update", "delete", "unchanged"]
    changes: list[FieldChange]


class HarnessStatus(BaseModel):
    client: Client
    target: str
    config_path: str
    configured: bool
    managed: bool
    recoverable: bool
    drift: bool
    conflict: bool
    code: str | None = None
    detail: str | None = None
    model: str | None = None
    default_subagent_model: str | None = None
    gateway_ready: bool


class HarnessPreview(BaseModel):
    client: Client
    target: str
    operation: Literal["apply", "restore"]
    revision: str
    files: list[FilePreview]
    gateway_ready: bool


class HarnessResult(BaseModel):
    operation: Literal["apply", "restore"]
    changed: bool
    status: HarnessStatus


class TargetInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_dir: str | None = Field(
        default=None, description="Client home directory; explicit override"
    )


def target_path(client: Client, override: str | None) -> Path:
    # Construct defaults only on an explicit Harness request; never on import/export.
    value = override or os.environ.get("CODEX_HOME" if client == "codex" else "DSH_HOME")
    path = (
        Path(value).expanduser()
        if value
        else Path.home() / (".codex" if client == "codex" else ".dsh")
    )
    # abspath preserves symlinks for the file safety boundary to reject, unlike resolve().
    return Path(os.path.abspath(path))


def _record_id(client: Client, target: Path) -> str:
    return client + ":" + hashlib.sha256(os.path.normcase(str(target)).encode()).hexdigest()


def _revision(changes: list[FileChange]) -> str:
    digest = hashlib.sha256()
    for change in changes:
        for value in (str(change.path), change.before, change.after):
            data = value.encode() if value is not None else b""
            digest.update((b"null" if value is None else b"text") + len(data).to_bytes(8) + data)
    return digest.hexdigest()


class HarnessManager:
    def __init__(self, storage: Storage, config: RuntimeConfig, *, gateway_ready: bool):
        self.storage, self.config, self.gateway_ready = storage, config, gateway_ready

    def _load(self, client: Client, target: Path) -> Snapshot | None:
        try:
            raw = self.storage.harness.read_snapshot(_record_id(client, target))
            snapshot = Snapshot.model_validate_json(raw) if raw is not None else None
        except ValueError, RuntimeError:
            raise HarnessError(
                "snapshot_unavailable", "Protected recovery state could not be read"
            ) from None
        if snapshot is not None and (snapshot.client != client or snapshot.target != str(target)):
            raise HarnessError("snapshot_mismatch", "Recovery state belongs to another target")
        if snapshot:
            for name in {*snapshot.files, *snapshot.pending_before, *snapshot.pending_after}:
                if not Path(name).is_relative_to(target):
                    raise HarnessError(
                        "snapshot_mismatch", "Recovery file is outside its client target"
                    )
        return snapshot

    def _save(self, snapshot: Snapshot) -> None:
        config_path = (
            str(Path(snapshot.target) / "config.toml")
            if snapshot.client == "codex"
            else next(
                iter(snapshot.files or snapshot.pending_before),
                str(Path(snapshot.target) / "settings.yaml"),
            )
        )
        self.storage.harness.save(
            record_id=_record_id(snapshot.client, Path(snapshot.target)),
            client=snapshot.client,
            config_path=config_path,
            snapshot=snapshot.model_dump_json().encode(),
            applied_at=datetime.now(UTC).isoformat(),
        )

    def _models(self) -> list[ModelRecord]:
        providers = {item.id: item for item in self.storage.providers.list()}
        result = []
        for model in self.storage.models.list():
            provider = providers.get(model.provider_id)
            if (
                not model.visible
                or provider is None
                or not set(model.input_modalities) & {"text", "image"}
            ):
                continue
            try:
                validate_provider(provider)
            except ValueError:
                continue
            protocol = (
                provider.protocol
                if provider.kind == "chatgpt"
                else model.protocol or provider.protocol
            )
            allowed = responses_efforts(protocol)
            levels = tuple(
                level
                for level in model.reasoning_levels
                if model.supports_reasoning is not False and level in allowed
            )
            result.append(replace(model, reasoning_levels=levels))
        return result

    def _base_url(self) -> str:
        host = self.config.host
        if host == "0.0.0.0":
            host = "127.0.0.1"
        elif host == "::":
            host = "::1"
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        return f"http://{host}:{self.config.port}/v1"

    def _restore_plan(
        self, client: Client, target: Path, snapshot: Snapshot | None
    ) -> list[FileChange]:
        if snapshot is None:
            return []
        if snapshot.phase == "pending":
            return self._recovery_changes(snapshot)
        return (codex if client == "codex" else dsh).prepare_restore(target, snapshot)

    def _apply_plan(
        self,
        client: Client,
        target: Path,
        options: CodexOptions | DshOptions,
        snapshot: Snapshot | None,
    ) -> list[FileChange]:
        if snapshot is not None and snapshot.phase == "pending":
            raise HarnessError(
                "recovery_required", "Restore the interrupted operation before applying"
            )
        if client == "codex" and isinstance(options, CodexOptions):
            return codex.prepare_apply(target, options, self._models(), self._base_url(), snapshot)
        if client == "dsh" and isinstance(options, DshOptions):
            return dsh.prepare_apply(target, options, self._models(), self._base_url(), snapshot)
        raise HarnessError("invalid_options", "Harness options do not match the client")

    def status(self, client: Client, target: Path) -> HarnessStatus:
        snapshot = None
        configured = False
        config_path = str(target / ("config.toml" if client == "codex" else "settings.yaml"))
        code = detail = None
        recoverable = False
        model = subagent_model = None
        try:
            snapshot = self._load(client, target)
            if client == "codex":
                config_path, configured, model, subagent_model = codex.inspect_target(target)
            else:
                config_path, configured = dsh.inspect_target(target)
            if snapshot is not None:
                self._restore_plan(client, target, snapshot)
                recoverable = True
                if snapshot.phase == "pending":
                    code, detail = (
                        "recovery_required",
                        "An interrupted operation can be rolled back",
                    )
                elif client == "dsh" and config_path not in snapshot.files:
                    code, detail = (
                        "target_changed",
                        "DSH now uses another configuration store; restore the recorded store first",
                    )
            elif configured:
                code, detail = (
                    "unmanaged_configuration",
                    "Ferry configuration exists without a recovery snapshot",
                )
            elif client == "codex":
                codex.inspect_conflict(target)
        except HarnessError as error:
            code, detail = error.code, error.message
        if snapshot is not None and not recoverable:
            try:
                self._restore_plan(client, target, snapshot)
                recoverable = True
            except HarnessError:
                pass
        return HarnessStatus(
            client=client,
            target=str(target),
            config_path=config_path,
            configured=configured,
            managed=snapshot is not None,
            recoverable=recoverable,
            drift=code is not None and snapshot is not None,
            conflict=code is not None,
            code=code,
            detail=detail,
            model=model,
            default_subagent_model=subagent_model,
            gateway_ready=self.gateway_ready,
        )

    def preview(
        self,
        client: Client,
        target: Path,
        options: CodexOptions | DshOptions | None = None,
    ) -> HarnessPreview:
        snapshot = self._load(client, target)
        changes = (
            self._restore_plan(client, target, snapshot)
            if options is None
            else self._apply_plan(client, target, options, snapshot)
        )
        return HarnessPreview(
            client=client,
            target=str(target),
            operation="restore" if options is None else "apply",
            revision=_revision(changes),
            gateway_ready=self.gateway_ready,
            files=[
                FilePreview(
                    path=str(item.path),
                    action="unchanged"
                    if item.before == item.after
                    else "delete"
                    if item.after is None
                    else "create"
                    if item.before is None
                    else "update",
                    changes=item.changes,
                )
                for item in changes
            ],
        )

    @contextmanager
    def _locks(self, client: Client, target: Path, *, restoring: bool = False) -> Iterator[None]:
        key = _record_id(client, target).replace(":", "-")
        with exclusive_lock(self.config.data_dir / "runtime" / f"harness-{key}.lock"):
            if client != "dsh":
                yield
                return
            snapshot = self._load(client, target) if restoring else None
            if restoring and snapshot is None:
                yield
                return
            if snapshot is not None and (snapshot.files or snapshot.pending_before):
                config_path = next(iter(snapshot.files or snapshot.pending_before))
            else:
                config_path, _ = dsh.inspect_target(target)
            path = dsh.lock_path(Path(config_path))
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                path.mkdir()
            except FileExistsError:
                raise HarnessError(
                    "client_busy", "DSH is editing its configuration; retry later"
                ) from None
            try:
                yield
            finally:
                path.rmdir()

    @staticmethod
    def _recovery_changes(snapshot: Snapshot) -> list[FileChange]:
        changes = []
        for name, before in snapshot.pending_before.items():
            current = read_text(Path(name))
            if current not in (before, snapshot.pending_after[name]):
                raise HarnessError(
                    "recovery_conflict", "A file changed after an interrupted operation", Path(name)
                )
            changes.append(
                FileChange(
                    Path(name),
                    current,
                    before,
                    [],
                    [FieldChange(field="interrupted operation", operation="remove")],
                )
            )
        return changes

    def _recover(self, snapshot: Snapshot) -> None:
        changes = self._recovery_changes(snapshot)
        for change in changes:
            if read_text(change.path) != change.before:
                raise HarnessError(
                    "recovery_conflict", "A file changed during recovery", change.path
                )
            if change.before != change.after:
                write_text(change.path, change.after)
        if snapshot.previous is None:
            self.storage.harness.delete(_record_id(snapshot.client, Path(snapshot.target)))
        else:
            try:
                self._save(Snapshot.model_validate_json(snapshot.previous))
            except ValidationError:
                raise HarnessError(
                    "snapshot_unavailable", "Previous recovery state is invalid"
                ) from None

    def commit(
        self,
        client: Client,
        target: Path,
        options: CodexOptions | DshOptions | None,
        revision: str | None = None,
    ) -> HarnessResult:
        with self._locks(client, target, restoring=options is None):
            snapshot = self._load(client, target)
            if snapshot is not None and snapshot.phase == "pending" and options is None:
                if revision is not None and revision != _revision(self._recovery_changes(snapshot)):
                    raise HarnessError("stale_preview", "Files changed after preview; review again")
                self._recover(snapshot)
                return HarnessResult(
                    operation="restore", changed=True, status=self.status(client, target)
                )
            changes = (
                self._restore_plan(client, target, snapshot)
                if options is None
                else self._apply_plan(client, target, options, snapshot)
            )
            if revision is not None and revision != _revision(changes):
                raise HarnessError("stale_preview", "Files changed after preview; review again")
            if not changes:
                return HarnessResult(
                    operation="restore" if options is None else "apply",
                    changed=False,
                    status=self.status(client, target),
                )
            files = dict(snapshot.files) if snapshot else {}
            for item in changes:
                key = str(item.path)
                if item.after is None:
                    files.pop(key, None)
                    continue
                files[key] = StoredFile(
                    original=item.baseline
                    if item.rebase
                    else files[key].original
                    if key in files
                    else item.before,
                    applied=item.after,
                    owned=item.owned,
                )
            if (
                options is not None
                and snapshot is not None
                and files == snapshot.files
                and all(item.before == item.after for item in changes)
            ):
                return HarnessResult(
                    operation="apply", changed=False, status=self.status(client, target)
                )
            pending = Snapshot(
                client=client,
                target=str(target),
                files=files,
                phase="pending",
                pending_before={str(item.path): item.before for item in changes},
                pending_after={str(item.path): item.after for item in changes},
                previous=snapshot.model_dump_json() if snapshot else None,
                restoring=options is None,
            )
            self._save(pending)
            try:
                for item in changes:
                    if read_text(item.path) != item.before:
                        raise HarnessError(
                            "concurrent_edit", "Configuration changed during apply", item.path
                        )
                    if item.before != item.after:
                        write_text(item.path, item.after)
                if options is None:
                    self.storage.harness.delete(_record_id(client, target))
                else:
                    self._save(Snapshot(client=client, target=str(target), files=files))
            except Exception:
                try:
                    self._recover(pending)
                except Exception:
                    raise HarnessError(
                        "recovery_required", "Operation failed; protected recovery state retained"
                    ) from None
                raise HarnessError(
                    "apply_failed", "Operation failed and its file changes were rolled back"
                ) from None
            return HarnessResult(
                operation="restore" if options is None else "apply",
                changed=any(item.before != item.after for item in changes),
                status=self.status(client, target),
            )
