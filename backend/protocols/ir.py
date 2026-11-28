"""Shared conversation IR; opaque provider state is not portable conversation text."""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import JsonValue

from backend.providers.registry import Protocol

type JsonObject = dict[str, JsonValue]
type Role = Literal["system", "developer", "user", "assistant", "tool"]


class ProtocolError(ValueError):
    def __init__(self, message: str, *, code: str = "unsupported_semantics", status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(slots=True)
class TextBlock:
    text: str
    signature: str | None = None
    source: Protocol | None = None


@dataclass(slots=True)
class ImageBlock:
    url: str | None = None
    media_type: str | None = None
    data: str | None = None
    detail: str | None = None


@dataclass(slots=True)
class ReasoningBlock:
    text: str = ""
    signature: str | None = None
    source: Protocol | None = None
    redacted: bool = False


@dataclass(slots=True)
class ToolCallBlock:
    call_id: str
    name: str
    arguments: str
    signature: str | None = None
    source: Protocol | None = None


@dataclass(slots=True)
class ToolResultBlock:
    call_id: str
    content: str
    name: str | None = None
    is_error: bool = False


type Block = TextBlock | ImageBlock | ReasoningBlock | ToolCallBlock | ToolResultBlock


@dataclass(slots=True)
class Message:
    role: Role
    blocks: list[Block] = field(default_factory=list)


@dataclass(slots=True)
class Tool:
    name: str
    parameters: JsonObject
    description: str | None = None
    strict: bool | None = None


@dataclass(slots=True)
class RequestIR:
    messages: list[Message]
    tools: list[Tool] = field(default_factory=list)
    stream: bool = False
    temperature: float | None = None
    top_p: float | None = None
    max_output_tokens: int | None = None
    stop: list[str] | None = None
    reasoning_effort: str | None = None
    reasoning_budget: int | None = None
    tool_choice: str | None = None
    # None means unspecified; a function choice uses "function:<name>".
    parallel_tool_calls: bool | None = None
    source: Protocol | None = None


@dataclass(slots=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cached_input_tokens: int | None = None


@dataclass(slots=True)
class ResponseIR:
    blocks: list[Block] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = "stop"
    response_id: str | None = None
