"""Private recovery state and safe public change summaries."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

type Client = Literal["codex", "dsh"]


class HarnessError(Exception):
    def __init__(self, code: str, message: str, path: Path | None = None):
        self.code, self.message, self.path = code, message, path
        super().__init__(message)


class StoredFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    original: str | None
    applied: str | None
    owned: list[str]


class Snapshot(BaseModel):
    """Serialized only through the DPAPI-backed harness repository."""

    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    client: Client
    target: str
    files: dict[str, StoredFile]
    phase: Literal["applied", "pending"] = "applied"
    # Durable write-ahead state: recover a partial operation without losing external edits.
    pending_before: dict[str, str | None] = Field(default_factory=dict)
    pending_after: dict[str, str | None] = Field(default_factory=dict)
    previous: str | None = None
    restoring: bool = False


class FieldChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str
    operation: Literal["set", "remove"]
    value: JsonValue = None


@dataclass(slots=True)
class FileChange:
    path: Path
    before: str | None
    after: str | None
    owned: list[str]
    changes: list[FieldChange] = field(default_factory=list)
    baseline: str | None = None
    rebase: bool = False
