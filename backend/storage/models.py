"""Model metadata provenance and atomic directory merges, without generation policy."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict

from backend.storage.records import ModelRecord

type ModelProtocol = Literal["openai-chat", "openai-responses", "anthropic", "google-genai"]
type FieldSource = Literal[
    "manual",
    "discovered",
    "openai",
    "models_dev",
    "codex",
    "static",
    "default",
    "unlisted",
    "directory",
]


class MetadataPatch(BaseModel):
    """Only explicitly supplied fields override a lower-priority metadata source."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    display_name: str | None = None
    context_length: int | None = None
    input_modalities: tuple[str, ...] = ("text",)
    reasoning_levels: tuple[str, ...] = ()
    visible: bool = True
    priority: int = 0
    protocol: ModelProtocol | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    supports_reasoning: bool | None = None
    codex_context_window: int | None = None
    codex_max_context_window: int | None = None


@dataclass(frozen=True, slots=True)
class ModelSources:
    manual: MetadataPatch = field(default_factory=MetadataPatch)
    discovered: MetadataPatch = field(default_factory=MetadataPatch)
    static: MetadataPatch = field(default_factory=MetadataPatch)
    listed: bool | None = None
    models_dev: MetadataPatch = field(default_factory=MetadataPatch)
    codex: MetadataPatch = field(default_factory=MetadataPatch)
    openai: MetadataPatch = field(default_factory=MetadataPatch)

    def resolve(self, record: ModelRecord) -> tuple[ModelRecord, dict[str, FieldSource]]:
        layers: tuple[tuple[FieldSource, MetadataPatch], ...] = (
            ("static", self.static),
            ("codex", self.codex),
            ("models_dev", self.models_dev),
            ("openai", self.openai),
            ("discovered", self.discovered),
            ("manual", self.manual),
        )
        values: dict[str, object] = {}
        origins: dict[str, FieldSource] = {key: "default" for key in MetadataPatch.model_fields}
        for source, patch in layers:
            for key in patch.model_fields_set:
                values[key] = getattr(patch, key)
                origins[key] = source
        if not values.get("display_name"):
            values["display_name"] = record.native_model_id
            origins["display_name"] = "default"
        if self.listed is False and not (
            self.manual.model_fields_set or self.static.model_fields_set
        ):
            values["visible"] = False
            origins["visible"] = "unlisted"
        elif origins["visible"] == "discovered":
            origins["visible"] = "directory"
        merged = MetadataPatch.model_validate(values)
        return replace(record, **merged.model_dump()), origins


def record_metadata(record: ModelRecord) -> MetadataPatch:
    payload = {
        name: value
        for name, value in asdict(record).items()
        if name in MetadataPatch.model_fields and (value is not None or name == "context_length")
    }
    return MetadataPatch.model_validate(payload)


def _merge(*patches: MetadataPatch) -> MetadataPatch:
    payload: dict[str, object] = {}
    for patch in patches:
        payload.update(patch.model_dump(exclude_unset=True))
    return MetadataPatch.model_validate(payload)


class Models:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def _write(self, record: ModelRecord) -> None:
        self._db.execute(
            """INSERT INTO models (
                route_id, provider_id, native_model_id, display_name,
                context_length, input_modalities, reasoning_levels, visible, priority, protocol,
                max_input_tokens, max_output_tokens, supports_reasoning,
                codex_context_window, codex_max_context_window
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(route_id) DO UPDATE SET provider_id=excluded.provider_id,
            native_model_id=excluded.native_model_id, display_name=excluded.display_name,
            context_length=excluded.context_length, input_modalities=excluded.input_modalities,
            reasoning_levels=excluded.reasoning_levels, visible=excluded.visible,
            priority=excluded.priority, protocol=excluded.protocol,
            max_input_tokens=excluded.max_input_tokens, max_output_tokens=excluded.max_output_tokens,
            supports_reasoning=excluded.supports_reasoning,
            codex_context_window=excluded.codex_context_window,
            codex_max_context_window=excluded.codex_max_context_window""",
            (
                record.route_id,
                record.provider_id,
                record.native_model_id,
                record.display_name,
                record.context_length,
                json.dumps(record.input_modalities),
                json.dumps(record.reasoning_levels),
                record.visible,
                record.priority,
                record.protocol,
                record.max_input_tokens,
                record.max_output_tokens,
                record.supports_reasoning,
                record.codex_context_window,
                record.codex_max_context_window,
            ),
        )

    def list(self, provider_id: str | None = None) -> list[ModelRecord]:
        sql = (
            "SELECT route_id, provider_id, native_model_id, display_name, context_length, "
            "input_modalities, reasoning_levels, visible, priority, models.protocol, "
            "max_input_tokens, max_output_tokens, supports_reasoning, "
            "codex_context_window, codex_max_context_window, providers.slug FROM models JOIN providers ON providers.id=models.provider_id"
        )
        parameters: tuple[str, ...] = ()
        if provider_id is not None:
            sql += " WHERE provider_id=?"
            parameters = (provider_id,)
        return [
            ModelRecord(
                row[0],
                row[1],
                row[2],
                row[3],
                row[4],
                tuple(json.loads(row[5])),
                tuple(json.loads(row[6])),
                bool(row[7]),
                row[8],
                row[9],
                row[10],
                row[11],
                None if row[12] is None else bool(row[12]),
                row[13],
                row[14],
                row[15],
            )
            for row in self._db.execute(sql + " ORDER BY priority DESC, route_id", parameters)
        ]

    def get(self, route_id: str) -> ModelRecord | None:
        return next((row for row in self.list() if row.route_id == route_id), None)

    def sources(self, route_id: str) -> ModelSources:
        row = self._db.execute(
            "SELECT manual, discovered, static, listed, models_dev, codex, openai "
            "FROM model_sources WHERE route_id=?",
            (route_id,),
        ).fetchone()
        if row is None:
            raise KeyError("Unknown model route")
        return ModelSources(
            MetadataPatch.model_validate_json(row[0]),
            MetadataPatch.model_validate_json(row[1]),
            MetadataPatch.model_validate_json(row[2]),
            None if row[3] is None else bool(row[3]),
            MetadataPatch.model_validate_json(row[4]),
            MetadataPatch.model_validate_json(row[5]),
            MetadataPatch.model_validate_json(row[6]),
        )

    def _store_sources(self, route_id: str, sources: ModelSources) -> None:
        self._db.execute(
            """INSERT INTO model_sources (
                route_id, manual, discovered, static, listed, models_dev, codex, openai
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(route_id) DO UPDATE SET manual=excluded.manual,
            discovered=excluded.discovered, static=excluded.static, listed=excluded.listed,
            models_dev=excluded.models_dev, codex=excluded.codex, openai=excluded.openai""",
            (
                route_id,
                sources.manual.model_dump_json(exclude_unset=True),
                sources.discovered.model_dump_json(exclude_unset=True),
                sources.static.model_dump_json(exclude_unset=True),
                sources.listed,
                sources.models_dev.model_dump_json(exclude_unset=True),
                sources.codex.model_dump_json(exclude_unset=True),
                sources.openai.model_dump_json(exclude_unset=True),
            ),
        )

    def _materialize(self, record: ModelRecord, sources: ModelSources) -> ModelRecord:
        resolved, _ = sources.resolve(record)
        self._write(resolved)
        self._store_sources(record.route_id, sources)
        return resolved

    def save(self, record: ModelRecord) -> None:
        """Legacy save is an explicit, complete manual metadata edit."""
        with self._db:
            previous = self.get(record.route_id)
            sources = (
                self.sources(record.route_id)
                if previous
                and (previous.provider_id, previous.native_model_id)
                == (record.provider_id, record.native_model_id)
                else ModelSources()
            )
            self._materialize(
                record,
                replace(sources, manual=record_metadata(record)),
            )

    def _set(self, route_id: str, patch: MetadataPatch, *, manual: bool) -> ModelRecord:
        record = self.get(route_id)
        if record is None:
            raise KeyError("Unknown model route")
        sources = self.sources(route_id)
        return self._materialize(
            record,
            replace(sources, manual=_merge(sources.manual, patch))
            if manual
            else replace(sources, static=_merge(sources.static, patch)),
        )

    def set_manual(self, route_id: str, patch: MetadataPatch) -> ModelRecord:
        with self._db:
            return self._set(route_id, patch, manual=True)

    def set_visibility(self, provider_id: str, changes: Mapping[str, bool]) -> None:
        with self._db:
            records = {row.route_id: row for row in self.list(provider_id)}
            for route_id, visible in changes.items():
                record = records[route_id]
                if record.visible == visible:
                    continue
                sources = self.sources(route_id)
                manual = _merge(sources.manual, MetadataPatch(visible=visible))
                self._materialize(record, replace(sources, manual=manual))

    def set_static(self, route_id: str, patch: MetadataPatch) -> ModelRecord:
        with self._db:
            return self._set(route_id, patch, manual=False)

    def clear_overrides(
        self, route_id: str, *, source: str = "manual", fields: Sequence[str] | None = None
    ) -> ModelRecord:
        if source not in {"manual", "static"}:
            raise ValueError("Only manual or static metadata can be cleared")
        if fields is not None and set(fields) - MetadataPatch.model_fields.keys():
            raise ValueError("Unknown metadata field")
        with self._db:
            record = self.get(route_id)
            if record is None:
                raise KeyError("Unknown model route")
            sources = self.sources(route_id)
            previous = sources.manual if source == "manual" else sources.static
            remaining = previous.model_dump(exclude_unset=True) if fields is not None else {}
            for field_name in fields or ():
                remaining.pop(field_name, None)
            patch = MetadataPatch.model_validate(remaining)
            return self._materialize(
                record,
                replace(sources, manual=patch)
                if source == "manual"
                else replace(sources, static=patch),
            )

    def _ensure(self, provider_id: str, native_model_id: str) -> list[ModelRecord]:
        records = [row for row in self.list(provider_id) if row.native_model_id == native_model_id]
        if records:
            return records
        route_id = f"{quote(provider_id, safe='')}/{quote(native_model_id, safe='')}"
        if self.get(route_id) is not None:
            raise ValueError("Generated model route conflicts with an existing manual route")
        record = ModelRecord(route_id, provider_id, native_model_id, native_model_id)
        self._write(record)
        self._store_sources(route_id, ModelSources())
        return [record]

    def add_static(
        self, provider_id: str, native_model_id: str, patch: MetadataPatch
    ) -> list[ModelRecord]:
        with self._db:
            return [
                self._set(row.route_id, patch, manual=False)
                for row in self._ensure(provider_id, native_model_id)
            ]

    def refresh(
        self,
        provider_id: str,
        discovered: Mapping[str, MetadataPatch],
        *,
        models_dev: Mapping[str, MetadataPatch] | None = None,
        codex: Mapping[str, MetadataPatch] | None = None,
        openai: Mapping[str, MetadataPatch] | None = None,
    ) -> list[ModelRecord]:
        """Commit one directory. Omitted supplements retain their last successful snapshot."""
        empty = MetadataPatch()
        with self._db:
            for native_model_id, patch in discovered.items():
                for record in self._ensure(provider_id, native_model_id):
                    sources = self.sources(record.route_id)
                    updated = replace(
                        sources,
                        discovered=_merge(sources.discovered, patch),
                        listed=True,
                        models_dev=sources.models_dev
                        if models_dev is None
                        else models_dev.get(native_model_id, empty),
                        codex=sources.codex if codex is None else codex.get(native_model_id, empty),
                        openai=sources.openai
                        if openai is None
                        else openai.get(native_model_id, empty),
                    )
                    self._materialize(record, updated)
            for record in self.list(provider_id):
                if record.native_model_id not in discovered:
                    sources = self.sources(record.route_id)
                    if sources.listed is not None:
                        self._materialize(record, replace(sources, listed=False))
        return self.list(provider_id)

    def delete(self, route_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM models WHERE route_id=?", (route_id,))
