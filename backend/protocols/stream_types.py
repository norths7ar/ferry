"""Protocol-neutral incremental events and response accumulation."""

from collections.abc import AsyncIterable
from dataclasses import dataclass
from typing import Literal

from backend.providers.registry import Protocol

from .ir import (
    Block,
    JsonObject,
    ProtocolError,
    ReasoningBlock,
    ResponseIR,
    TextBlock,
    ToolCallBlock,
    Usage,
)


def usage_from(protocol: Protocol, payload: JsonObject) -> Usage:
    raw = payload.get("usageMetadata" if protocol == "google-genai" else "usage")
    if not isinstance(raw, dict):
        return Usage()

    def count(key: str) -> int | None:
        value = raw.get(key)
        return (
            value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
        )

    def detail(group: str, key: str) -> int | None:
        nested = raw.get(group)
        value = nested.get(key) if isinstance(nested, dict) else None
        return (
            value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None
        )

    if protocol == "google-genai":
        return Usage(
            count("promptTokenCount"),
            count("candidatesTokenCount"),
            count("thoughtsTokenCount"),
            count("cachedContentTokenCount"),
        )
    if protocol == "openai-chat":
        return Usage(
            count("prompt_tokens"),
            count("completion_tokens"),
            detail("completion_tokens_details", "reasoning_tokens"),
            detail("prompt_tokens_details", "cached_tokens"),
        )
    if protocol == "openai-responses":
        return Usage(
            count("input_tokens"),
            count("output_tokens"),
            detail("output_tokens_details", "reasoning_tokens"),
            detail("input_tokens_details", "cached_tokens"),
        )
    return Usage(
        count("input_tokens"),
        count("output_tokens"),
        count("reasoning_tokens"),
        count("cache_read_input_tokens"),
    )


@dataclass(slots=True)
class StreamEvent:
    kind: Literal["text", "reasoning", "tool", "signature", "usage", "finish"]
    index: int = 0
    text: str = ""
    call_id: str = ""
    name: str = ""
    signature: str | None = None
    source: Protocol | None = None
    usage: Usage | None = None
    finish_reason: str | None = None
    response_id: str | None = None
    redacted: bool = False


def merge_usage(previous: Usage, incoming: Usage) -> Usage:
    """Reported stream counts are cumulative snapshots, never token deltas."""
    return Usage(
        **{
            field: getattr(incoming, field)
            if getattr(incoming, field) is not None
            else getattr(previous, field)
            for field in (
                "input_tokens",
                "output_tokens",
                "reasoning_tokens",
                "cached_input_tokens",
            )
        }
    )


class StreamAccumulator:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self._slots: dict[tuple[str, int], TextBlock | ReasoningBlock | ToolCallBlock] = {}
        self.usage = Usage()
        self.finish_reason: str | None = None
        self.response_id: str | None = None

    def feed(self, event: StreamEvent) -> None:
        if event.response_id:
            self.response_id = event.response_id
        if event.usage is not None:
            self.usage = merge_usage(self.usage, event.usage)
        if event.kind == "finish":
            self.finish_reason = event.finish_reason or "stop"
            return
        if event.kind == "usage":
            return
        if event.kind == "signature":
            matches = [
                block
                for (kind, index), block in self._slots.items()
                if index == event.index and kind in {"tool", "reasoning", "text"}
            ]
            if len(matches) != 1:
                raise ProtocolError(
                    "Upstream signature has no unambiguous content block",
                    status=502,
                    code="invalid_stream",
                )
            block = matches[0]
            block.signature = (block.signature or "") + (event.signature or "")
            block.source = event.source
            return
        key = (event.kind, event.index)
        if key not in self._slots:
            block = (
                TextBlock("")
                if event.kind == "text"
                else ReasoningBlock(source=event.source)
                if event.kind == "reasoning"
                else ToolCallBlock("", "", "", source=event.source)
            )
            self._slots[key] = block
            self.blocks.append(block)
        block = self._slots[key]
        if isinstance(block, ReasoningBlock) and event.redacted:
            block.redacted = True
        if isinstance(block, ToolCallBlock):
            block.call_id += event.call_id
            block.name += event.name
            block.arguments += event.text
        else:
            block.text += event.text
        if event.signature:
            block.signature = (block.signature or "") + event.signature
            block.source = event.source

    def response(self) -> ResponseIR:
        if self.finish_reason is None:
            raise ProtocolError(
                "Upstream stream ended without a terminal event",
                status=502,
                code="incomplete_stream",
            )
        for block in self.blocks:
            if isinstance(block, ToolCallBlock) and (not block.call_id or not block.name):
                raise ProtocolError(
                    "Upstream function call is missing its identity",
                    status=502,
                    code="invalid_stream",
                )
        return ResponseIR(self.blocks, self.usage, self.finish_reason, self.response_id)


async def collect_stream(events: AsyncIterable[StreamEvent]) -> ResponseIR:
    accumulator = StreamAccumulator()
    async for event in events:
        accumulator.feed(event)
    return accumulator.response()
