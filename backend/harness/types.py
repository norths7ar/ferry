"""Client options, private recovery state and safe public change summaries."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

type Client = Literal["codex", "dsh"]
type Nonempty = Annotated[str, Field(min_length=1)]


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


class DshOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")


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
