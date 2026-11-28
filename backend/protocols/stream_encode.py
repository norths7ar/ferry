"""One IR event encoder per inbound wire, never per protocol pair.

Event ordering follows OpenCodex protocols/stream_encode.py (MIT;
THIRD_PARTY_NOTICES.md), without its generation policies or hidden defaults.
"""

import json
import time
from collections.abc import AsyncIterable, AsyncIterator
from uuid import uuid4

from backend.providers.registry import Protocol

from .ir import JsonObject, ProtocolError, ReasoningBlock, TextBlock, ToolCallBlock, Usage
from .sse import sse
from .stream_types import StreamAccumulator, StreamEvent


def _usage(protocol: Protocol, usage: Usage) -> JsonObject:
    if protocol == "openai-chat":
        value: JsonObject = {
            "prompt_tokens": usage.input_tokens,
            "completion_tokens": usage.output_tokens,
            "total_tokens": usage.input_tokens + usage.output_tokens
            if usage.input_tokens is not None and usage.output_tokens is not None
            else None,
        }
        if usage.reasoning_tokens is not None:
            value["completion_tokens_details"] = {"reasoning_tokens": usage.reasoning_tokens}
        if usage.cached_input_tokens is not None:
            value["prompt_tokens_details"] = {"cached_tokens": usage.cached_input_tokens}
        return value
    value = {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens}
    if protocol == "anthropic" and usage.cached_input_tokens is not None:
        value["cache_read_input_tokens"] = usage.cached_input_tokens
    return value


class StreamEncoder:
    def __init__(self, protocol: Protocol, model: str, response_id: str | None = None) -> None:
        if protocol == "google-genai":
            raise ProtocolError("Google GenAI is not an inbound protocol")
        self.protocol: Protocol = protocol
        self.model = model
        self.id = (
            response_id
            or (
                "resp_"
                if protocol == "openai-responses"
                else "msg_"
                if protocol == "anthropic"
                else "chatcmpl_"
            )
            + uuid4().hex
        )
        self.accumulator = StreamAccumulator()
        self.sequence = 0
        self.created = int(time.time())
        self.slots: dict[tuple[str, int], int] = {}
        self.items: list[JsonObject] = []
        self.tool_text: dict[int, int] = {}
        self.tool_identity: dict[int, tuple[str, str]] = {}
        self._started = False

    def _event(self, kind: str, body: JsonObject) -> bytes:
        value: JsonObject = {"type": kind, **body}
        if self.protocol == "openai-responses":
            value["sequence_number"] = self.sequence
            self.sequence += 1
        return sse(value, kind)

    def _chat(
        self, delta: JsonObject, finish: str | None = None, usage: Usage | None = None
    ) -> bytes:
        value: JsonObject = {
            "id": self.id,
            "object": "chat.completion.chunk",
            "created": self.created,
            "model": self.model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        }
        if usage is not None:
            value["usage"] = _usage(self.protocol, usage)
        return sse(value)

    def start(self) -> list[bytes]:
        if self._started:
            return []
        self._started = True
        if self.protocol == "openai-chat":
            return [self._chat({"role": "assistant"})]
        if self.protocol == "anthropic":
            return [
                self._event(
                    "message_start",
                    {
                        "message": {
                            "id": self.id,
                            "type": "message",
                            "role": "assistant",
                            "model": self.model,
                            "content": [],
                            "stop_reason": None,
                            "stop_sequence": None,
                            "usage": _usage(self.protocol, Usage()),
                        }
                    },
                )
            ]
        body: JsonObject = {
            "id": self.id,
            "object": "response",
            "created_at": self.created,
            "model": self.model,
            "status": "in_progress",
            "output": [],
            "usage": None,
            "error": None,
        }
        return [
            self._event("response.created", {"response": body}),
            self._event("response.in_progress", {"response": body}),
        ]

    def _slot(self, key: tuple[str, int], item: JsonObject) -> tuple[int, list[bytes]]:
        if key in self.slots:
            return self.slots[key], []
        index = len(self.items)
        self.slots[key] = index
        self.items.append(item)
        if self.protocol == "openai-responses":
            return index, [
                self._event(
                    "response.output_item.added", {"output_index": index, "item": item.copy()}
                )
            ]
        return index, [
            self._event("content_block_start", {"index": index, "content_block": item.copy()})
        ]

    def _text(self, event: StreamEvent) -> list[bytes]:
        if not event.text:
            return []
        reasoning = event.kind == "reasoning"
        if self.protocol == "openai-chat":
            return [self._chat({"reasoning_content" if reasoning else "content": event.text})]
        if self.protocol == "anthropic":
            item: JsonObject = (
                {"type": "thinking", "thinking": ""} if reasoning else {"type": "text", "text": ""}
            )
            index, result = self._slot((event.kind, event.index), item)
            result.append(
                self._event(
                    "content_block_delta",
                    {
                        "index": index,
                        "delta": {
                            "type": "thinking_delta" if reasoning else "text_delta",
                            "thinking" if reasoning else "text": event.text,
                        },
                    },
                )
            )
            return result
        item = {
            "id": ("rs_" if reasoning else "msg_") + uuid4().hex,
            "type": "reasoning" if reasoning else "message",
        }
        if reasoning:
            item["summary"] = []
        else:
            item.update(role="assistant", status="in_progress", content=[])
        index, result = self._slot((event.kind, event.index), item)
        identifier = self.items[index]["id"]
        index_field = "summary_index" if reasoning else "content_index"
        if result:
            part: JsonObject = (
                {"type": "summary_text", "text": ""}
                if reasoning
                else {"type": "output_text", "text": "", "annotations": []}
            )
            result.append(
                self._event(
                    "response.reasoning_summary_part.added"
                    if reasoning
                    else "response.content_part.added",
                    {"output_index": index, "item_id": identifier, index_field: 0, "part": part},
                )
            )
        result.append(
            self._event(
                "response.reasoning_summary_text.delta"
                if reasoning
                else "response.output_text.delta",
                {"output_index": index, "item_id": identifier, index_field: 0, "delta": event.text},
            )
        )
        return result

    def _tool(self, event: StreamEvent, *, final: bool = False) -> list[bytes]:
        if self.protocol == "openai-chat":
            function: JsonObject = {}
            call: JsonObject = {"index": event.index, "type": "function", "function": function}
            if event.name:
                function["name"] = event.name
            if event.text:
                function["arguments"] = event.text
            if event.call_id:
                call["id"] = event.call_id
            return [self._chat({"tool_calls": [call]})] if not final else []
        block = self.accumulator._slots.get(("tool", event.index))
        if not isinstance(block, ToolCallBlock) or not block.call_id or not block.name:
            return []
        if not block.arguments and not final:
            return []
        previous_identity = self.tool_identity.get(event.index)
        if previous_identity and previous_identity != (block.call_id, block.name):
            raise ProtocolError(
                "Function identity changed after argument streaming began",
                status=502,
                code="invalid_stream",
            )
        self.tool_identity[event.index] = (block.call_id, block.name)
        item: JsonObject
        if self.protocol == "openai-responses":
            item = {
                "id": "fc_" + uuid4().hex,
                "type": "function_call",
                "status": "in_progress",
                "call_id": block.call_id,
                "name": block.name,
                "arguments": "",
            }
        else:
            item = {"type": "tool_use", "id": block.call_id, "name": block.name, "input": {}}
        index, result = self._slot(("tool", event.index), item)
        emitted = self.tool_text.get(event.index, 0)
        delta = block.arguments[emitted:]
        self.tool_text[event.index] = len(block.arguments)
        if delta:
            if self.protocol == "openai-responses":
                result.append(
                    self._event(
                        "response.function_call_arguments.delta",
                        {"output_index": index, "item_id": self.items[index]["id"], "delta": delta},
                    )
                )
            else:
                result.append(
                    self._event(
                        "content_block_delta",
                        {
                            "index": index,
                            "delta": {"type": "input_json_delta", "partial_json": delta},
                        },
                    )
                )
        return result

    def feed(self, event: StreamEvent) -> list[bytes]:
        self.accumulator.feed(event)
        if event.kind in {"text", "reasoning"}:
            return self._text(event)
        if event.kind == "tool":
            return self._tool(event)
        # Provider signatures remain in the accumulator for target-bound continuation;
        # they are never presented as another provider's cryptographic state.
        return []

    def finish(self) -> list[bytes]:
        from .responses import encode_response

        response = self.accumulator.response()
        result: list[bytes] = []
        for key, block in self.accumulator._slots.items():
            if isinstance(block, ToolCallBlock):
                result.extend(self._tool(StreamEvent("tool", index=key[1]), final=True))
            if isinstance(block, ReasoningBlock) and block.signature and not block.text:
                raise ProtocolError(
                    "Opaque-only reasoning cannot be represented across protocols", status=502
                )
        final = encode_response(self.protocol, response, self.model, response_id=self.id)
        if self.protocol == "openai-chat":
            return [self._chat({}, response.finish_reason, response.usage), b"data: [DONE]\n\n"]
        for key, index in self.slots.items():
            block = self.accumulator._slots[key]
            item = self.items[index]
            if isinstance(block, ToolCallBlock):
                if self.protocol == "openai-responses":
                    item.update(status="completed", arguments=block.arguments or "{}")
                    result.append(
                        self._event(
                            "response.function_call_arguments.done",
                            {
                                "output_index": index,
                                "item_id": item["id"],
                                "arguments": block.arguments or "{}",
                            },
                        )
                    )
                else:
                    try:
                        arguments = json.loads(block.arguments or "{}")
                    except ValueError:
                        raise ProtocolError(
                            "Upstream function arguments are invalid JSON",
                            status=502,
                            code="invalid_stream",
                        ) from None
                    if not isinstance(arguments, dict):
                        raise ProtocolError("Function arguments must be an object", status=502)
                    item["input"] = arguments
            elif isinstance(block, TextBlock | ReasoningBlock):
                reasoning = isinstance(block, ReasoningBlock)
                if self.protocol == "openai-responses":
                    part: JsonObject = (
                        {"type": "summary_text", "text": block.text}
                        if reasoning
                        else {"type": "output_text", "text": block.text, "annotations": []}
                    )
                    item["summary" if reasoning else "content"] = [part]
                    if not reasoning:
                        item["status"] = "completed"
                    index_field = "summary_index" if reasoning else "content_index"
                    result.append(
                        self._event(
                            "response.reasoning_summary_text.done"
                            if reasoning
                            else "response.output_text.done",
                            {
                                "output_index": index,
                                "item_id": item["id"],
                                index_field: 0,
                                "text": block.text,
                            },
                        )
                    )
                    result.append(
                        self._event(
                            "response.reasoning_summary_part.done"
                            if reasoning
                            else "response.content_part.done",
                            {
                                "output_index": index,
                                "item_id": item["id"],
                                index_field: 0,
                                "part": part,
                            },
                        )
                    )
                else:
                    item["thinking" if reasoning else "text"] = block.text
            result.append(
                self._event("response.output_item.done", {"output_index": index, "item": item})
                if self.protocol == "openai-responses"
                else self._event("content_block_stop", {"index": index})
            )
        if self.protocol == "openai-responses":
            final["output"] = list(self.items)
            result.append(
                self._event(
                    "response.incomplete"
                    if response.finish_reason in {"length", "content_filter"}
                    else "response.completed",
                    {"response": final},
                )
            )
        else:
            result.extend(
                [
                    self._event(
                        "message_delta",
                        {
                            "delta": {
                                "stop_reason": final.get("stop_reason"),
                                "stop_sequence": None,
                            },
                            "usage": _usage(self.protocol, response.usage),
                        },
                    ),
                    self._event("message_stop", {}),
                ]
            )
        return result

    def error(self, message: str, code: str = "upstream_error") -> list[bytes]:
        if self.protocol == "openai-responses":
            return [
                self._event(
                    "response.failed",
                    {
                        "response": {
                            "id": self.id,
                            "object": "response",
                            "status": "failed",
                            "output": [],
                            "error": {"code": code, "message": message},
                        }
                    },
                )
            ]
        return [
            sse(
                {"type": "error", "error": {"type": code, "code": code, "message": message}},
                "error",
            )
        ]


async def encode_stream(
    protocol: Protocol,
    events: AsyncIterable[StreamEvent],
    model: str,
    response_id: str | None = None,
) -> AsyncIterator[bytes]:
    encoder = StreamEncoder(protocol, model, response_id)
    for chunk in encoder.start():
        yield chunk
    async for event in events:
        for chunk in encoder.feed(event):
            yield chunk
    for chunk in encoder.finish():
        yield chunk
