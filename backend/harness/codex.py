"""Codex-specific reversible TOML fields and a private generated model catalog.

Follows the official Codex config schema. No native auth or model-cache file is inspected.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Annotated

import tomlkit
from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, model_validator
from tomlkit.container import OutOfOrderTableProxy
from tomlkit.items import Comment, InlineTable, Item, Table
from tomlkit.toml_document import TOMLDocument

from backend.storage import ModelRecord

from .files import read_text
from .types import FieldChange, FileChange, HarnessError, Snapshot, StoredFile

type Node = TOMLDocument | Table | InlineTable | OutOfOrderTableProxy
type Nonempty = Annotated[str, Field(min_length=1)]
JSON = TypeAdapter(JsonValue)
CATALOG = "ferry-models.json"
ROOT_FIELDS = ("model", "model_provider", "model_catalog_json")


class RoleProjection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")]
    model: Nonempty
    description: Nonempty


class CodexOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: Nonempty
    default_subagent_model: Nonempty | None = Field(
        default=None,
        description="Omit to preserve the current setting; null restores the pre-Ferry setting",
    )
    roles: list[RoleProjection] | None = None

    @model_validator(mode="after")
    def unique_roles(self) -> CodexOptions:
        names = [role.name.casefold() for role in self.roles or []]
        if len(set(names)) != len(names):
            raise ValueError("Role names must be unique")
        reserved = {
            "default_subagent_model",
            "default_subagent_reasoning_effort",
            "enabled",
            "max_depth",
            "max_threads",
            "max_concurrent_threads_per_session",
            "interrupt_message",
        }
        if any(role.name in reserved for role in self.roles or []):
            raise ValueError("Role name is reserved by Codex")
        return self


def _parse(source: str | None, path: Path) -> TOMLDocument:
    try:
        return tomlkit.parse((source or "").removeprefix("\ufeff"))
    except Exception:
        raise HarnessError(
            "invalid_config", "Codex configuration is not valid TOML.", path
        ) from None


def _get(document: Node, field: str) -> tuple[bool, JsonValue]:
    current: object = document
    for part in field.split("."):
        if (
            not isinstance(current, (TOMLDocument, Table, InlineTable, OutOfOrderTableProxy))
            or part not in current
        ):
            return False, None
        current = current[part]
    if isinstance(current, (Item, OutOfOrderTableProxy)):
        current = current.unwrap()
    return True, JSON.validate_python(current)


def _same(left: tuple[bool, JsonValue], right: tuple[bool, JsonValue]) -> bool:
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def _put(document: Node, field: str, value: JsonValue, path: Path) -> None:
    parent = document
    for part in field.split(".")[:-1]:
        if part not in parent:
            parent[part] = tomlkit.table()
        child = parent[part]
        if not isinstance(child, (Table, InlineTable, OutOfOrderTableProxy)):
            raise HarnessError(
                "invalid_config", "Codex managed field has a non-table parent.", path
            )
        parent = child
    parent[field.split(".")[-1]] = value


def _remove(document: Node, field: str) -> None:
    parent = document
    chain: list[tuple[Node, str]] = []
    for part in field.split(".")[:-1]:
        if part not in parent:
            return
        child = parent[part]
        if not isinstance(child, (Table, InlineTable, OutOfOrderTableProxy)):
            return
        chain.append((parent, part))
        parent = child
    key = field.split(".")[-1]
    if key not in parent:
        return
    item = parent[key]
    comment = item.trivia.comment if isinstance(item, Item) else ""
    del parent[key]
    if comment and isinstance(document, (TOMLDocument, Table)):
        document.add(tomlkit.comment(comment.removeprefix("#").strip()))
    for ancestor, part in reversed(chain):
        child = ancestor[part]
        if (
            isinstance(child, Table)
            and not child
            and not any(isinstance(item, Comment) for _, item in child.value.body)
            and not child.trivia.comment
        ):
            del ancestor[part]


def _restore_field(document: Node, original: Node, field: str, path: Path) -> None:
    present, value = _get(original, field)
    if present:
        _put(document, field, value, path)
    else:
        _remove(document, field)


def _validate_fields(document: Node, record: StoredFile, path: Path) -> None:
    applied = _parse(record.applied, path)
    for field in record.owned:
        if not _same(_get(document, field), _get(applied, field)):
            raise HarnessError(
                "managed_field_changed", f"Codex managed field changed: {field}.", path
            )


def _record(snapshot: Snapshot | None, path: Path) -> StoredFile | None:
    return snapshot.files.get(str(path)) if snapshot else None


def _render(document: TOMLDocument, source: str | None) -> str:
    result = tomlkit.dumps(document)
    if source is not None and source.startswith("\ufeff"):
        result = "\ufeff" + result
    if source is not None and "\r\n" in source:
        result = result.replace("\r\n", "\n").replace("\n", "\r\n")
    return result


def inspect_target(target: Path) -> tuple[str, bool, str | None, str | None]:
    path = target / "config.toml"
    document = _parse(read_text(path), path)
    configured = _get(document, "model_provider") == (True, "ferry")
    for field in (*ROOT_FIELDS, "agents.default_subagent_model"):
        present, value = _get(document, field)
        if present and not isinstance(value, str):
            raise HarnessError("invalid_config", "Codex routing fields must be strings.", path)
    model = _get(document, "model")[1]
    subagent_model = _get(document, "agents.default_subagent_model")[1]
    return (
        str(path),
        configured,
        model if isinstance(model, str) else None,
        subagent_model if isinstance(subagent_model, str) else None,
    )


def inspect_conflict(target: Path) -> None:
    path = target / "config.toml"
    document = _parse(read_text(path), path)
    if _get(document, "model_providers.ferry")[0] or _get(document, "model_provider") == (
        True,
        "ferry",
    ):
        raise HarnessError(
            "unmanaged_provider", "The Codex Ferry provider exists without a recovery record.", path
        )


def catalog_models(models: list[ModelRecord]) -> list[ModelRecord]:
    return sorted(
        (model for model in models if model.visible and "text" in model.input_modalities),
        key=lambda model: (-model.priority, model.route_id),
    )


def _catalog(models: list[ModelRecord]) -> str:
    rows: list[dict[str, JsonValue]] = []
    for priority, model in enumerate(catalog_models(models)):
        # The client's default and upper bound can both be below the API capacity.
        maximum = model.codex_max_context_window or model.context_length
        if maximum and model.context_length:
            maximum = min(maximum, model.context_length)
        window = model.codex_context_window or maximum
        if window and maximum:
            window = min(window, maximum)
        rows.append(
            {
                "slug": model.public_id,
                "display_name": model.display_name,
                "description": f"Ferry · {model.provider_slug}",
                "supported_reasoning_levels": [
                    {"effort": effort, "description": effort} for effort in model.reasoning_levels
                ],
                "shell_type": "unified_exec",
                "visibility": "list",
                "supported_in_api": True,
                "priority": priority,
                "support_verbosity": False,
                "supports_reasoning_summaries": False,
                "supports_reasoning_summary_parameter": False,
                "supports_search_tool": False,
                "supports_parallel_tool_calls": False,
                "prefer_websockets": False,
                "apply_patch_tool_type": None,
                "truncation_policy": {"mode": "tokens", "limit": 10000},
                "experimental_supported_tools": [],
                "input_modalities": [
                    value for value in model.input_modalities if value in {"text", "image"}
                ],
                "context_window": window,
                "max_context_window": maximum,
            }
        )
    return json.dumps({"models": rows}, ensure_ascii=False, indent=2) + "\n"


def _exclusive(
    path: Path, content: str | None, record: StoredFile | None, label: str, value: JsonValue = None
) -> FileChange:
    before = read_text(path)
    if record is None and before is not None:
        raise HarnessError(
            "unmanaged_file",
            "A generated Codex file already exists without a recovery record.",
            path,
        )
    if record is not None and before != record.applied:
        raise HarnessError(
            "managed_file_changed", "A generated Codex file changed outside Ferry.", path
        )
    return FileChange(
        path=path,
        before=before,
        after=content,
        owned=["*"],
        changes=[
            FieldChange(
                field=label, operation="set" if content is not None else "remove", value=value
            )
        ]
        if before != content
        else [],
    )


def prepare_apply(
    target: Path,
    options: CodexOptions,
    models: list[ModelRecord],
    base_url: str,
    snapshot: Snapshot | None,
) -> list[FileChange]:
    subagent_selected = "default_subagent_model" in options.model_fields_set
    catalog = catalog_models(models)
    # Older configurations and management clients can still select a route by its internal ID.
    available = {model.route_id: model.public_id for model in catalog}
    available.update((model.public_id, model.public_id) for model in catalog)
    requested = [
        options.model,
        *(
            [options.default_subagent_model]
            if subagent_selected and options.default_subagent_model
            else []
        ),
        *(role.model for role in options.roles or []),
    ]
    if any(model not in available for model in requested):
        raise HarnessError(
            "model_unavailable",
            "Choose a visible, text-capable Ferry model for each Codex selection.",
            target / "config.toml",
        )
    path = target / "config.toml"
    before = read_text(path)
    document = _parse(before, path)
    record = _record(snapshot, path)
    if record:
        _validate_fields(document, record, path)
    elif _get(document, "model_providers.ferry")[0] or _get(document, "model_provider") == (
        True,
        "ferry",
    ):
        raise HarnessError(
            "unmanaged_provider", "The Codex Ferry provider exists without a recovery record.", path
        )
    profile = document.get("profile")
    if isinstance(profile, str):
        profiles = document.get("profiles")
        active_profile = (
            profiles.get(profile)
            if isinstance(profiles, (Table, InlineTable, OutOfOrderTableProxy))
            else None
        )
        for field in ROOT_FIELDS:
            if (
                isinstance(active_profile, (Table, InlineTable, OutOfOrderTableProxy))
                and field in active_profile
            ):
                raise HarnessError(
                    "profile_override",
                    "The active Codex profile overrides routing; select a non-overriding profile first.",
                    path,
                )
    desired: dict[str, JsonValue] = {
        "model": available[options.model],
        "model_provider": "ferry",
        "model_catalog_json": str(target / CATALOG),
        "model_providers.ferry.name": "Ferry",
        "model_providers.ferry.base_url": base_url,
        "model_providers.ferry.wire_api": "responses",
        "model_providers.ferry.requires_openai_auth": False,
    }
    if subagent_selected and options.default_subagent_model:
        desired["agents.default_subagent_model"] = available[options.default_subagent_model]
    elif not subagent_selected and record and "agents.default_subagent_model" in record.owned:
        desired["agents.default_subagent_model"] = _get(document, "agents.default_subagent_model")[
            1
        ]
    if options.roles is None and record:
        # A client that does not edit roles must not release their ownership.
        for field in record.owned:
            parts = field.split(".")
            if (
                len(parts) == 3
                and parts[0] == "agents"
                and parts[2]
                in {
                    "config_file",
                    "description",
                }
            ):
                desired[field] = _get(document, field)[1]
    files = [
        _exclusive(
            target / CATALOG,
            _catalog(models),
            _record(snapshot, target / CATALOG),
            "models",
            [
                {
                    "route_id": model.route_id,
                    "public_id": model.public_id,
                    "display_name": model.display_name,
                    "priority": model.priority,
                }
                for model in catalog
            ],
        )
    ]
    for role in options.roles or []:
        role_field = f"agents.{role.name}"
        owned = record.owned if record else []
        if _get(document, role_field)[0] and role_field + ".config_file" not in owned:
            raise HarnessError(
                "unmanaged_role", "A requested Codex role already belongs to the user.", path
            )
        role_path = target / f"ferry-role-{role.name}.toml"
        desired[role_field + ".config_file"] = str(role_path)
        desired[role_field + ".description"] = role.description
        role_document = tomlkit.document()
        role_document["model"] = available[role.model]
        role_document["model_provider"] = "ferry"
        files.append(
            _exclusive(
                role_path,
                tomlkit.dumps(role_document),
                _record(snapshot, role_path),
                role_field,
                {"model": available[role.model], "model_provider": "ferry"},
            )
        )
    baseline = before
    if record:
        if before == record.applied:
            baseline = record.original
        else:
            baseline_document = copy.deepcopy(document)
            baseline_original = _parse(record.original, path)
            for field in record.owned:
                _restore_field(baseline_document, baseline_original, field, path)
            baseline = _render(baseline_document, before)
    changes: list[FieldChange] = []
    if record:
        original = _parse(record.original, path)
        for field in set(record.owned) - desired.keys():
            _restore_field(document, original, field, path)
            changes.append(FieldChange(field=field, operation="remove", value=None))
    for field, value in desired.items():
        if not _same(_get(document, field), (True, value)):
            _put(document, field, value, path)
            changes.append(FieldChange(field=field, operation="set", value=value))
    files.insert(
        0,
        FileChange(
            path=path,
            before=before,
            after=_render(document, before),
            owned=list(desired),
            changes=changes,
            baseline=baseline,
            rebase=True,
        ),
    )
    planned = {str(file.path) for file in files}
    for previous_path, previous in snapshot.files.items() if snapshot else []:
        if previous_path not in planned:
            files.append(
                _exclusive(
                    Path(previous_path),
                    previous.applied if options.roles is None else previous.original,
                    previous,
                    "preserved_role" if options.roles is None else "removed_role",
                )
            )
    return files


def prepare_restore(target: Path, snapshot: Snapshot) -> list[FileChange]:
    files: list[FileChange] = []
    config_path = target / "config.toml"
    for stored_path, record in snapshot.files.items():
        path = Path(stored_path)
        if path != config_path:
            files.append(_exclusive(path, record.original, record, "generated_file"))
            continue
        before = read_text(path)
        document = _parse(before, path)
        _validate_fields(document, record, path)
        if before == record.applied:
            after = record.original
        else:
            original = _parse(record.original, path)
            for field in record.owned:
                _restore_field(document, original, field, path)
            after = _render(document, before)
        files.append(
            FileChange(
                path=path,
                before=before,
                after=after,
                owned=record.owned,
                changes=[
                    FieldChange(field=field, operation="remove", value=None)
                    for field in record.owned
                ],
            )
        )
    return files
