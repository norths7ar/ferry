"""Public v1 service responses and private runtime records for Ferry."""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

type State = Literal["running", "stopped", "warning", "unknown"]


@dataclass(frozen=True)
class Status:
    state: State
    detail: str
    pid: int | None = None


class ServiceError(Exception):
    def __init__(self, detail: str, state: State = "unknown") -> None:
        super().__init__(detail)
        self.state: State = state


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    schema_version: Literal[1] = 1
    pid: int = Field(gt=0)
    created: float
    host: str
    port: int = Field(ge=1, le=65535)
    data_dir: str
    root: str
    python: str
    event: str = Field(pattern=r"^Local\\ferry-[0-9a-f]{32}$")
    stdout: str
    stderr: str


class Health(BaseModel):
    model_config = ConfigDict(strict=True)

    schema_version: Literal[1]
    service: Literal["ferry"]
    ok: bool
    pid: int = Field(gt=0)
    port: int = Field(ge=1, le=65535)
    detail: str
