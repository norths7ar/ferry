"""Four upstream streams into one incremental event representation.

Adapted behavior from OpenCodex streaming decoders and Inkwell Google SSE;
see THIRD_PARTY_NOTICES.md. This decoder is never required for native forwarding.
"""

import json
from collections.abc import AsyncIterable, AsyncIterator
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from backend.providers.registry import Protocol

from .ir import JsonObject, ProtocolError
from .sse import SSEDecoder, SSEFrame
from .stream_types import StreamEvent, usage_from

_OBJECT = TypeAdapter(JsonObject)


def object_data(frame: SSEFrame) -> JsonObject:
    try:
        return _OBJECT.validate_json(frame.data)
    except ValidationError:
        raise ProtocolError(
            "Upstream SSE contains an invalid JSON object", status=502, code="invalid_stream"
        ) from None


def _object(value: object) -> JsonObject:
    try:
        return _OBJECT.validate_python(value)
    except ValidationError:
        raise ProtocolError(
            "Upstream stream contains an invalid object", status=502, code="invalid_stream"
        ) from None


def _text(value: object, default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise ProtocolError(
            "Upstream stream contains a non-text delta", status=502, code="invalid_stream"
        )
    return value


def _index(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ProtocolError(
            "Upstream stream has an invalid content index", status=502, code="invalid_stream"
        )
    return value


class StreamDecoder:
    def __init__(self, protocol: Protocol) -> None:
        self.protocol: Protocol = protocol
        self.terminal = False
        self.finish_reason = "stop"
        self.response_id: str | None = None
        self.tools: dict[str, int] = {}
        self.tool_indices: set[int] = set()
        self.block_types: dict[int, str] = {}
        self._anthropic_arguments: set[int] = set()
        self.seen_parts: set[tuple[str, int]] = set()
        self._response_text: dict[tuple[str, int], str] = {}
        self._response_arguments: dict[int, str] = {}
        self._last_google: tuple[str, int] | None = None
        self._google_signed = False
        self._next_google = 0

    def feed(self, frame: SSEFrame) -> list[StreamEvent]:
        if frame.data == "[DONE]":
            if self.protocol != "openai-chat":
                return []
            if not self.terminal:
                raise ProtocolError(
                    "Chat stream ended without a finish reason",
                    status=502,
                    code="incomplete_stream",
                )
            return []
        payload = object_data(frame)
        if payload.get("error") or payload.get("type") in {"error", "response.failed"}:
            raise ProtocolError(
                "Upstream reported a stream failure", status=502, code="upstream_error"
            )
        if self.protocol == "openai-chat":
            return self._chat(payload)
        if self.protocol == "openai-responses":
            return self._responses(payload)
        if self.protocol == "anthropic":
            return self._anthropic(payload)
        return self._google(payload)

    def _chat(self, payload: JsonObject) -> list[StreamEvent]:
        events = [StreamEvent("usage", usage=usage_from(self.protocol, payload))]
        identifier = payload.get("id")
        if isinstance(identifier, str):
            self.response_id = identifier
        choices = payload.get("choices", [])
        if not isinstance(choices, list):
            raise ProtocolError(
                "Chat stream choices must be a list", status=502, code="invalid_stream"
            )
        for raw in choices:
            choice = _object(raw)
            if choice.get("index", 0) != 0:
                raise ProtocolError("Cross-protocol streams support one completion", status=502)
            delta = _object(choice.get("delta") or {})
            if delta.get("refusal"):
                raise ProtocolError(
                    "Upstream refused the request", status=502, code="content_filter"
                )
            for name, kind in (
                ("content", "text"),
                ("reasoning_content", "reasoning"),
                ("reasoning", "reasoning"),
            ):
                value = delta.get(name)
                if value:
                    events.append(
                        StreamEvent(
                            "text" if kind == "text" else "reasoning",
                            text=_text(value),
                            source=self.protocol,
                        )
                    )
            for key in ("audio", "function_call", "reasoning_details"):
                if delta.get(key):
                    raise ProtocolError(f"Cannot translate streamed Chat {key}", status=502)
            tools = delta.get("tool_calls", [])
            if not isinstance(tools, list):
                raise ProtocolError(
                    "Invalid streamed tool calls", status=502, code="invalid_stream"
                )
            for raw_tool in tools:
                tool = _object(raw_tool)
                index = _index(tool.get("index", 0))
                if tool.get("type", "function") != "function":
                    raise ProtocolError(
                        "Only ordinary function tools can be translated", status=502
                    )
                function = _object(tool.get("function") or {})
                self.tool_indices.add(index)
                events.append(
                    StreamEvent(
                        "tool",
                        index=index,
                        text=_text(function.get("arguments")),
                        call_id=_text(tool.get("id")),
                        name=_text(function.get("name")),
                        source=self.protocol,
                    )
                )
            reason = choice.get("finish_reason")
            if reason:
                if reason not in {"stop", "length", "tool_calls", "content_filter"}:
                    raise ProtocolError(
                        "Unsupported upstream finish reason", status=502, code="upstream_error"
                    )
                self.finish_reason = _text(reason)
                self.terminal = True
        return events

    def _responses(self, payload: JsonObject) -> list[StreamEvent]:
        kind = _text(payload.get("type"))
        index = _index(payload.get("output_index", 0))
        if kind in {"response.created", "response.in_progress"}:
            body = _object(payload.get("response") or {})
            self.response_id = _text(body.get("id")) or self.response_id
            return []
        if kind in {
            "response.output_text.delta",
            "response.reasoning_summary_text.delta",
            "response.reasoning_text.delta",
        }:
            content_kind = "text" if kind == "response.output_text.delta" else "reasoning"
            self.seen_parts.add((content_kind, index))
            text = _text(payload.get("delta"))
            key = (content_kind, index)
            self._response_text[key] = self._response_text.get(key, "") + text
            return [
                StreamEvent(
                    "text" if content_kind == "text" else "reasoning",
                    index=index,
                    text=text,
                    source=self.protocol,
                )
            ]
        if kind == "response.output_item.added":
            item = _object(payload.get("item"))
            item_type = item.get("type")
            if item_type == "function_call":
                item_id = _text(item.get("id"))
                if not item_id:
                    raise ProtocolError(
                        "Streamed function item has no ID", status=502, code="invalid_stream"
                    )
                self.tools[item_id] = index
                self.tool_indices.add(index)
                self.seen_parts.add(("tool", index))
                self._response_arguments[index] = _text(item.get("arguments"))
                return [
                    StreamEvent(
                        "tool",
                        index=index,
                        text=_text(item.get("arguments")),
                        call_id=_text(item.get("call_id")),
                        name=_text(item.get("name")),
                        source=self.protocol,
                    )
                ]
            if item_type not in {"message", "reasoning"}:
                raise ProtocolError("Unsupported streamed Responses output item", status=502)
            return []
        if kind == "response.function_call_arguments.delta":
            item_id = _text(payload.get("item_id"))
            if item_id not in self.tools:
                raise ProtocolError(
                    "Function delta arrived before its item", status=502, code="invalid_stream"
                )
            index = self.tools[item_id]
            text = _text(payload.get("delta"))
            self._response_arguments[index] = self._response_arguments.get(index, "") + text
            return [
                StreamEvent(
                    "tool",
                    index=index,
                    text=text,
                    source=self.protocol,
                )
            ]
        if kind in {"response.completed", "response.incomplete"}:
            body = _object(payload.get("response"))
            self.response_id = _text(body.get("id")) or self.response_id
            result = self._response_snapshot(body)
            result.append(StreamEvent("usage", usage=usage_from(self.protocol, body)))
            if kind == "response.incomplete":
                details = _object(body.get("incomplete_details") or {})
                reason = details.get("reason")
                if reason not in {"max_output_tokens", "content_filter", None}:
                    raise ProtocolError("Unsupported incomplete response reason", status=502)
                self.finish_reason = "content_filter" if reason == "content_filter" else "length"
            else:
                self.finish_reason = "tool_calls" if self.tool_indices else "stop"
            self.terminal = True
            return result
        if kind in {
            "response.output_item.done",
            "response.content_part.added",
            "response.content_part.done",
            "response.output_text.done",
            "response.function_call_arguments.done",
            "response.reasoning_summary_part.added",
            "response.reasoning_summary_part.done",
            "response.reasoning_summary_text.done",
            "response.reasoning_text.done",
        }:
            # Done snapshots are represented once by deltas, or by the terminal snapshot.
            return []
        raise ProtocolError("Unsupported Responses stream event", status=502)

    def _response_snapshot(self, body: JsonObject) -> list[StreamEvent]:
        events: list[StreamEvent] = []
        output = body.get("output", [])
        if not isinstance(output, list):
            raise ProtocolError(
                "Invalid Responses output snapshot", status=502, code="invalid_stream"
            )
        for index, raw in enumerate(output):
            item = _object(raw)
            kind = item.get("type")
            if kind == "function_call":
                arguments = _text(item.get("arguments"))
                if ("tool", index) not in self.seen_parts:
                    self.tool_indices.add(index)
                    events.append(
                        StreamEvent(
                            "tool",
                            index=index,
                            text=arguments,
                            call_id=_text(item.get("call_id")),
                            name=_text(item.get("name")),
                            source=self.protocol,
                        )
                    )
                else:
                    prior = self._response_arguments.get(index, "")
                    if not arguments.startswith(prior):
                        raise ProtocolError(
                            "Terminal function arguments contradict streamed deltas",
                            status=502,
                            code="invalid_stream",
                        )
                    if len(arguments) > len(prior):
                        events.append(
                            StreamEvent(
                                "tool",
                                index=index,
                                text=arguments[len(prior) :],
                                source=self.protocol,
                            )
                        )
            elif kind in {"message", "reasoning"}:
                event_kind = "text" if kind == "message" else "reasoning"
                blocks = item.get("content" if kind == "message" else "summary", [])
                if not isinstance(blocks, list):
                    raise ProtocolError(
                        "Invalid Responses content snapshot", status=502, code="invalid_stream"
                    )
                text = ""
                for raw_block in blocks:
                    block = _object(raw_block)
                    if block.get("type") not in {"output_text", "summary_text", "reasoning_text"}:
                        raise ProtocolError("Unsupported Responses output content", status=502)
                    if block.get("annotations"):
                        raise ProtocolError(
                            "Response annotations cannot cross protocols", status=502
                        )
                    text += _text(block.get("text"))
                prior = self._response_text.get((event_kind, index), "")
                if not text.startswith(prior):
                    raise ProtocolError(
                        "Terminal response text contradicts streamed deltas",
                        status=502,
                        code="invalid_stream",
                    )
                if len(text) > len(prior):
                    events.append(
                        StreamEvent(
                            "text" if event_kind == "text" else "reasoning",
                            index=index,
                            text=text[len(prior) :],
                            source=self.protocol,
                        )
                    )
                if item.get("encrypted_content"):
                    events.append(
                        StreamEvent(
                            "reasoning",
                            index=index,
                            signature=_text(item["encrypted_content"]),
                            source=self.protocol,
                        )
                    )
            else:
                raise ProtocolError("Unsupported Responses terminal output item", status=502)
        return events

    def _anthropic(self, payload: JsonObject) -> list[StreamEvent]:
        kind = payload.get("type")
        if kind == "message_start":
            body = _object(payload.get("message"))
            self.response_id = _text(body.get("id")) or None
            return [StreamEvent("usage", usage=usage_from(self.protocol, body))]
        if kind == "content_block_start":
            index = _index(payload.get("index"))
            block = _object(payload.get("content_block"))
            block_type = _text(block.get("type"))
            self.block_types[index] = block_type
            if block_type == "tool_use":
                self.tool_indices.add(index)
                arguments = block.get("input")
                if arguments:
                    self._anthropic_arguments.add(index)
                return [
                    StreamEvent(
                        "tool",
                        index=index,
                        text=json.dumps(arguments, separators=(",", ":")) if arguments else "",
                        call_id=_text(block.get("id")),
                        name=_text(block.get("name")),
                        source=self.protocol,
                    )
                ]
            if block_type == "text":
                if block.get("citations"):
                    raise ProtocolError("Response citations cannot cross protocols", status=502)
                return [
                    StreamEvent(
                        "text", index=index, text=_text(block.get("text")), source=self.protocol
                    )
                ]
            if block_type == "thinking":
                return [
                    StreamEvent(
                        "reasoning",
                        index=index,
                        text=_text(block.get("thinking")),
                        signature=_text(block.get("signature")) or None,
                        source=self.protocol,
                    )
                ]
            if block_type == "redacted_thinking":
                return [
                    StreamEvent(
                        "reasoning",
                        index=index,
                        signature=_text(block.get("data")),
                        source=self.protocol,
                        redacted=True,
                    )
                ]
            raise ProtocolError("Unsupported Anthropic streamed block", status=502)
        if kind == "content_block_delta":
            index = _index(payload.get("index"))
            if index not in self.block_types:
                raise ProtocolError(
                    "Content delta arrived before its block", status=502, code="invalid_stream"
                )
            delta = _object(payload.get("delta"))
            delta_type = delta.get("type")
            if delta_type in {"text_delta", "thinking_delta", "input_json_delta"}:
                if delta_type == "input_json_delta" and delta.get("partial_json"):
                    self._anthropic_arguments.add(index)
                event_kind, field = {
                    "text_delta": ("text", "text"),
                    "thinking_delta": ("reasoning", "thinking"),
                    "input_json_delta": ("tool", "partial_json"),
                }[delta_type]
                return [
                    StreamEvent(
                        "text"
                        if event_kind == "text"
                        else "reasoning"
                        if event_kind == "reasoning"
                        else "tool",
                        index=index,
                        text=_text(delta.get(field)),
                        source=self.protocol,
                    )
                ]
            if delta_type == "signature_delta":
                return [
                    StreamEvent(
                        "signature",
                        index=index,
                        signature=_text(delta.get("signature")),
                        source=self.protocol,
                    )
                ]
            raise ProtocolError("Unsupported Anthropic stream delta", status=502)
        if kind == "message_delta":
            delta = _object(payload.get("delta") or {})
            reason = delta.get("stop_reason")
            if reason:
                mapped = {
                    "end_turn": "stop",
                    "stop_sequence": "stop",
                    "max_tokens": "length",
                    "tool_use": "tool_calls",
                    "refusal": "content_filter",
                }
                if reason not in mapped:
                    raise ProtocolError("Unsupported Anthropic stop reason", status=502)
                self.finish_reason = mapped[_text(reason)]
            return [StreamEvent("usage", usage=usage_from(self.protocol, payload))]
        if kind == "message_stop":
            self.terminal = True
            return []
        if kind == "content_block_stop":
            index = _index(payload.get("index"))
            if self.block_types.get(index) == "tool_use" and index not in self._anthropic_arguments:
                self._anthropic_arguments.add(index)
                return [StreamEvent("tool", index=index, text="{}", source=self.protocol)]
            return []
        if kind == "ping":
            return []
        raise ProtocolError("Unsupported Anthropic stream event", status=502)

    def _google(self, payload: JsonObject) -> list[StreamEvent]:
        events = [StreamEvent("usage", usage=usage_from(self.protocol, payload))]
        feedback = _object(payload.get("promptFeedback") or {})
        if feedback.get("blockReason") not in {None, "", "BLOCK_REASON_UNSPECIFIED"}:
            raise ProtocolError("Google rejected the prompt", status=502, code="content_filter")
        candidates = payload.get("candidates", [])
        if not isinstance(candidates, list):
            raise ProtocolError(
                "Invalid Google stream candidates", status=502, code="invalid_stream"
            )
        for raw in candidates:
            candidate = _object(raw)
            if candidate.get("index", 0) != 0:
                raise ProtocolError("Cross-protocol streams support one candidate", status=502)
            content = _object(candidate.get("content") or {})
            parts = content.get("parts", [])
            if not isinstance(parts, list):
                raise ProtocolError(
                    "Invalid Google stream parts", status=502, code="invalid_stream"
                )
            for raw_part in parts:
                part = _object(raw_part)
                signature = _text(part.get("thoughtSignature")) or None
                if "functionCall" in part:
                    call = _object(part["functionCall"])
                    name = _text(call.get("name"))
                    if not name:
                        raise ProtocolError(
                            "Google function call has no name", status=502, code="invalid_stream"
                        )
                    arguments = _object(call.get("args") or {})
                    index = self._next_google
                    self._next_google += 1
                    self.tool_indices.add(index)
                    events.append(
                        StreamEvent(
                            "tool",
                            index=index,
                            call_id=_text(call.get("id")) or "call_" + uuid4().hex,
                            name=name,
                            text=json.dumps(arguments, ensure_ascii=False, separators=(",", ":")),
                            signature=signature,
                            source=self.protocol,
                        )
                    )
                    self._last_google = ("tool", index)
                    self._google_signed = bool(signature)
                elif "text" in part:
                    kind = "reasoning" if part.get("thought") is True else "text"
                    if (
                        self._last_google is None
                        or self._last_google[0] != kind
                        or self._google_signed
                    ):
                        index = self._next_google
                        self._next_google += 1
                    else:
                        index = self._last_google[1]
                    events.append(
                        StreamEvent(
                            "reasoning" if kind == "reasoning" else "text",
                            index=index,
                            text=_text(part["text"]),
                            signature=signature,
                            source=self.protocol,
                        )
                    )
                    self._last_google = (kind, index)
                    self._google_signed = bool(signature)
                elif signature and self._last_google:
                    kind, index = self._last_google
                    events.append(
                        StreamEvent(
                            "signature", index=index, signature=signature, source=self.protocol
                        )
                    )
                    self._google_signed = True
                else:
                    raise ProtocolError("Unsupported Google streamed part", status=502)
            reason = candidate.get("finishReason")
            if reason:
                if reason not in {"STOP", "MAX_TOKENS"}:
                    raise ProtocolError(
                        "Google did not complete the request normally",
                        status=502,
                        code="upstream_error",
                    )
                self.terminal = True
                self.finish_reason = (
                    "length"
                    if reason == "MAX_TOKENS"
                    else "tool_calls"
                    if self.tool_indices
                    else "stop"
                )
        return events

    def finish(self) -> StreamEvent:
        if not self.terminal:
            raise ProtocolError(
                "Upstream stream ended without a terminal event",
                status=502,
                code="incomplete_stream",
            )
        return StreamEvent("finish", finish_reason=self.finish_reason, response_id=self.response_id)


async def decode_stream(
    protocol: Protocol, chunks: AsyncIterable[bytes]
) -> AsyncIterator[StreamEvent]:
    frames = SSEDecoder()
    decoder = StreamDecoder(protocol)
    async for chunk in chunks:
        for frame in frames.feed(chunk):
            for event in decoder.feed(frame):
                yield event
    for frame in frames.finish():
        for event in decoder.feed(frame):
            yield event
    yield decoder.finish()
