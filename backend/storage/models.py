"""Model metadata provenance and atomic directory merges, without generation policy."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict

from backend.storage.records import ModelRecord

type ModelProtocol = Literal["openai-chat", "openai-responses", "anthropic", "google-genai"]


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


@dataclass(frozen=True, slots=True)
class ModelSources:
    manual: MetadataPatch
    discovered: MetadataPatch
    static: MetadataPatch
    listed: bool | None


def record_metadata(record: ModelRecord) -> MetadataPatch:
    payload: dict[str, object] = {
        "display_name": record.display_name,
        "context_length": record.context_length,
        "input_modalities": record.input_modalities,
        "reasoning_levels": record.reasoning_levels,
        "visible": record.visible,
        "priority": record.priority,
    }
    if record.protocol is not None:
        payload["protocol"] = record.protocol
    return MetadataPatch.model_validate(payload)


def _merge(previous: MetadataPatch, incoming: MetadataPatch) -> MetadataPatch:
    return MetadataPatch.model_validate(
        previous.model_dump(exclude_unset=True) | incoming.model_dump(exclude_unset=True)
    )


class Models:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def _write(self, record: ModelRecord) -> None:
        self._db.execute(
            """INSERT INTO models (
                route_id, provider_id, native_model_id, display_name,
                context_length, input_modalities, reasoning_levels, visible, priority, protocol
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(route_id) DO UPDATE SET provider_id=excluded.provider_id,
            native_model_id=excluded.native_model_id, display_name=excluded.display_name,
            context_length=excluded.context_length, input_modalities=excluded.input_modalities,
            reasoning_levels=excluded.reasoning_levels, visible=excluded.visible,
            priority=excluded.priority, protocol=excluded.protocol""",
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
            ),
        )

    def list(self, provider_id: str | None = None) -> list[ModelRecord]:
        sql = (
            "SELECT route_id, provider_id, native_model_id, display_name, context_length, "
            "input_modalities, reasoning_levels, visible, priority, protocol FROM models"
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
            )
            for row in self._db.execute(sql + " ORDER BY priority DESC, route_id", parameters)
        ]

    def get(self, route_id: str) -> ModelRecord | None:
        return next((row for row in self.list() if row.route_id == route_id), None)

    def sources(self, route_id: str) -> ModelSources:
        row = self._db.execute(
            "SELECT manual, discovered, static, listed FROM model_sources WHERE route_id=?",
            (route_id,),
        ).fetchone()
        if row is None:
            raise KeyError("Unknown model route")
        return ModelSources(
            MetadataPatch.model_validate_json(row[0]),
            MetadataPatch.model_validate_json(row[1]),
            MetadataPatch.model_validate_json(row[2]),
            None if row[3] is None else bool(row[3]),
        )

    def _store_sources(self, route_id: str, sources: ModelSources) -> None:
        self._db.execute(
            """INSERT INTO model_sources VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(route_id) DO UPDATE SET manual=excluded.manual,
            discovered=excluded.discovered, static=excluded.static, listed=excluded.listed""",
            (
                route_id,
                sources.manual.model_dump_json(exclude_unset=True),
                sources.discovered.model_dump_json(exclude_unset=True),
                sources.static.model_dump_json(exclude_unset=True),
                sources.listed,
            ),
        )

    def _materialize(self, record: ModelRecord, sources: ModelSources) -> ModelRecord:
        merged = _merge(_merge(sources.static, sources.discovered), sources.manual)
        visible = merged.visible
        # A missing, exclusively discovered model remains recoverable but is not advertised.
        if sources.listed is False and not (
            sources.manual.model_fields_set or sources.static.model_fields_set
        ):
            visible = False
        resolved = ModelRecord(
            record.route_id,
            record.provider_id,
            record.native_model_id,
            merged.display_name or record.native_model_id,
            merged.context_length,
            merged.input_modalities,
            merged.reasoning_levels,
            visible,
            merged.priority,
            merged.protocol,
        )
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
                else ModelSources(MetadataPatch(), MetadataPatch(), MetadataPatch(), None)
            )
            self._materialize(
                record,
                ModelSources(
                    record_metadata(record), sources.discovered, sources.static, sources.listed
                ),
            )

    def _set(self, route_id: str, patch: MetadataPatch, *, manual: bool) -> ModelRecord:
        record = self.get(route_id)
        if record is None:
            raise KeyError("Unknown model route")
        sources = self.sources(route_id)
        return self._materialize(
            record,
            ModelSources(
                _merge(sources.manual, patch) if manual else sources.manual,
                sources.discovered,
                sources.static if manual else _merge(sources.static, patch),
                sources.listed,
            ),
        )

    def set_manual(self, route_id: str, patch: MetadataPatch) -> ModelRecord:
        with self._db:
            return self._set(route_id, patch, manual=True)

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
            for field in fields or ():
                remaining.pop(field, None)
            patch = MetadataPatch.model_validate(remaining)
            return self._materialize(
                record,
                ModelSources(
                    patch if source == "manual" else sources.manual,
                    sources.discovered,
                    patch if source == "static" else sources.static,
                    sources.listed,
                ),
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
        self._store_sources(
            route_id, ModelSources(MetadataPatch(), MetadataPatch(), MetadataPatch(), None)
        )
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
        self, provider_id: str, discovered: Mapping[str, MetadataPatch]
    ) -> list[ModelRecord]:
        """Commit one complete directory; failed pages never reach this transaction."""
        with self._db:
            for native_model_id, patch in discovered.items():
                for record in self._ensure(provider_id, native_model_id):
                    sources = self.sources(record.route_id)
                    self._materialize(
                        record,
                        ModelSources(
                            sources.manual, _merge(sources.discovered, patch), sources.static, True
                        ),
                    )
            for record in self.list(provider_id):
                if record.native_model_id not in discovered:
                    sources = self.sources(record.route_id)
                    if sources.listed is not None:
                        self._materialize(
                            record,
                            ModelSources(sources.manual, sources.discovered, sources.static, False),
                        )
        return self.list(provider_id)

    def delete(self, route_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM models WHERE route_id=?", (route_id,))
