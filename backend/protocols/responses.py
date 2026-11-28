"""Non-streaming response adapters using the shared response IR.

Wire layouts reference OpenCodex and Inkwell; see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import json
import time
from uuid import uuid4

from pydantic import JsonValue

from backend.providers.registry import Protocol

from .ir import JsonObject, ProtocolError, ReasoningBlock, ResponseIR, TextBlock, ToolCallBlock
from .requests import obj, seq, text
from .stream_types import usage_from


def _finish(value: JsonValue) -> str:
    if value in {"stop", "end_turn", "stop_sequence", "STOP", None}:
        return "stop"
    if value in {"tool_calls", "function_call", "tool_use"}:
        return "tool_calls"
    if value in {"length", "max_tokens", "MAX_TOKENS"}:
        return "length"
    raise ProtocolError(
        "Upstream stopped with an unsupported finish reason",
        status=502,
        code="upstream_protocol_error",
    )


def parse_response(protocol: Protocol, body: JsonObject) -> ResponseIR:
    if body.get("error"):
        raise ProtocolError(
            "Upstream reported a generation error", status=502, code="upstream_error"
        )
    result = ResponseIR(usage=usage_from(protocol, body))
    identifier = body.get("id") or body.get("responseId")
    result.response_id = identifier if isinstance(identifier, str) else None
    if protocol == "openai-chat":
        choices = seq(body.get("choices"), "choices")
        if len(choices) != 1:
            raise ProtocolError(
                "Expected exactly one upstream choice", status=502, code="upstream_protocol_error"
            )
        choice = obj(choices[0])
        message = obj(choice.get("message"))
        if message.get("refusal") or message.get("audio"):
            raise ProtocolError("Upstream response content cannot be translated", status=502)
        reasoning = message.get("reasoning_content")
        if reasoning is not None:
            result.blocks.append(ReasoningBlock(text(reasoning), source=protocol))
        content = message.get("content")
        if isinstance(content, str):
            result.blocks.append(TextBlock(content))
        elif content is not None:
            for raw in seq(content):
                part = obj(raw)
                if part.get("type") != "text":
                    raise ProtocolError("Upstream output is not text", status=502)
                result.blocks.append(TextBlock(text(part.get("text"))))
        for raw in seq(message.get("tool_calls", [])):
            call = obj(raw)
            if call.get("type") != "function":
                raise ProtocolError("Unsupported upstream tool call", status=502)
            function = obj(call.get("function"))
            result.blocks.append(
                ToolCallBlock(
                    text(call.get("id")),
                    text(function.get("name")),
                    text(function.get("arguments")),
                )
            )
        result.finish_reason = _finish(choice.get("finish_reason"))
    elif protocol == "openai-responses":
        if body.get("status") in {"failed", "cancelled", "queued", "in_progress"}:
            raise ProtocolError("Upstream response is not a completed generation", status=502)
        result.finish_reason = "length" if body.get("status") == "incomplete" else "stop"
        if body.get("status") == "incomplete":
            reason = obj(body.get("incomplete_details", {})).get("reason")
            if reason not in {None, "max_output_tokens"}:
                raise ProtocolError(
                    "Upstream response ended with unsupported incomplete reason", status=502
                )
        for raw in seq(body.get("output"), "output"):
            item = obj(raw)
            kind = item.get("type")
            if kind == "message":
                for raw_part in seq(item.get("content")):
                    part = obj(raw_part)
                    if part.get("type") != "output_text" or part.get("annotations"):
                        raise ProtocolError(
                            "Upstream output content cannot be translated", status=502
                        )
                    result.blocks.append(TextBlock(text(part.get("text"))))
            elif kind == "function_call":
                result.blocks.append(
                    ToolCallBlock(
                        text(item.get("call_id")),
                        text(item.get("name")),
                        text(item.get("arguments")),
                    )
                )
            elif kind == "reasoning":
                summaries: list[str] = []
                for raw_summary in seq(item.get("summary", [])):
                    summary = obj(raw_summary)
                    if summary.get("type") != "summary_text":
                        raise ProtocolError("Unsupported reasoning summary", status=502)
                    summaries.append(text(summary.get("text")))
                encrypted = item.get("encrypted_content")
                result.blocks.append(
                    ReasoningBlock(
                        "".join(summaries), text(encrypted) if encrypted else None, protocol
                    )
                )
            else:
                raise ProtocolError("Unsupported upstream Responses output item", status=502)
    elif protocol == "anthropic":
        for raw in seq(body.get("content")):
            part = obj(raw)
            kind = part.get("type")
            if kind == "text":
                if part.get("citations"):
                    raise ProtocolError("Citations cannot cross protocols", status=502)
                result.blocks.append(TextBlock(text(part.get("text"))))
            elif kind == "thinking":
                signature = part.get("signature")
                result.blocks.append(
                    ReasoningBlock(
                        text(part.get("thinking")), text(signature) if signature else None, protocol
                    )
                )
            elif kind == "redacted_thinking":
                result.blocks.append(
                    ReasoningBlock("", text(part.get("data")), protocol, redacted=True)
                )
            elif kind == "tool_use":
                result.blocks.append(
                    ToolCallBlock(
                        text(part.get("id")),
                        text(part.get("name")),
                        json.dumps(obj(part.get("input"))),
                    )
                )
            else:
                raise ProtocolError("Unsupported upstream Anthropic block", status=502)
        result.finish_reason = _finish(body.get("stop_reason"))
    else:
        feedback = obj(body.get("promptFeedback", {}))
        if feedback.get("blockReason") not in {None, "BLOCK_REASON_UNSPECIFIED"}:
            raise ProtocolError(
                "Google blocked the prompt", status=502, code="upstream_content_filter"
            )
        candidates = seq(body.get("candidates"), "candidates")
        if len(candidates) != 1:
            raise ProtocolError("Expected exactly one Google candidate", status=502)
        candidate = obj(candidates[0])
        for raw in seq(obj(candidate.get("content")).get("parts")):
            part = obj(raw)
            signature = part.get("thoughtSignature")
            signature = text(signature) if signature else None
            if "functionCall" in part:
                call = obj(part["functionCall"])
                call_id = call.get("id")
                result.blocks.append(
                    ToolCallBlock(
                        text(call_id) if call_id else "call_" + uuid4().hex,
                        text(call.get("name")),
                        json.dumps(obj(call.get("args", {}))),
                        signature,
                        protocol,
                    )
                )
            elif "text" in part:
                if part.get("thought") is True:
                    result.blocks.append(ReasoningBlock(text(part["text"]), signature, protocol))
                else:
                    result.blocks.append(TextBlock(text(part["text"]), signature, protocol))
            elif signature and result.blocks:
                last = result.blocks[-1]
                if isinstance(last, TextBlock | ReasoningBlock | ToolCallBlock):
                    last.signature = (last.signature or "") + signature
            else:
                raise ProtocolError("Unsupported Google response part", status=502)
        result.finish_reason = _finish(candidate.get("finishReason"))
    if result.finish_reason == "stop" and any(
        isinstance(block, ToolCallBlock) for block in result.blocks
    ):
        result.finish_reason = "tool_calls"
    return result


def encode_response(
    protocol: Protocol, response: ResponseIR, model: str, response_id: str | None = None
) -> JsonObject:
    if response.finish_reason not in {"stop", "tool_calls", "length"}:
        raise ProtocolError(
            "Upstream finish reason cannot be represented as successful output",
            status=502,
            code="upstream_content_filter"
            if response.finish_reason == "content_filter"
            else "upstream_protocol_error",
        )
    identifier = response_id or response.response_id or "resp_" + uuid4().hex
    usage = response.usage
    if protocol == "google-genai":
        raise ProtocolError("Google GenAI is outbound-only")
    content: list[JsonValue] = []
    calls: list[JsonValue] = []
    texts: list[str] = []
    reasoning: list[str] = []
    for block in response.blocks:
        if isinstance(block, TextBlock):
            texts.append(block.text)
            if protocol == "anthropic":
                content.append({"type": "text", "text": block.text})
            elif protocol == "openai-responses":
                content.append(
                    {
                        "id": "msg_" + uuid4().hex,
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": block.text, "annotations": []}],
                    }
                )
        elif isinstance(block, ReasoningBlock):
            if not block.text and block.signature and block.source != protocol:
                raise ProtocolError(
                    "Opaque-only reasoning cannot be represented by the client protocol", status=502
                )
            reasoning.append(block.text)
            if protocol == "anthropic":
                part: JsonObject = {"type": "thinking", "thinking": block.text}
                if block.signature and block.source == protocol:
                    part["signature"] = block.signature
                content.append(part)
            elif protocol == "openai-responses":
                part = {
                    "id": "rs_" + uuid4().hex,
                    "type": "reasoning",
                    "summary": [{"type": "summary_text", "text": block.text}] if block.text else [],
                }
                if block.signature and block.source == protocol:
                    part["encrypted_content"] = block.signature
                content.append(part)
        elif isinstance(block, ToolCallBlock):
            if protocol == "openai-chat":
                calls.append(
                    {
                        "id": block.call_id,
                        "type": "function",
                        "function": {"name": block.name, "arguments": block.arguments},
                    }
                )
            elif protocol == "openai-responses":
                content.append(
                    {
                        "type": "function_call",
                        "id": "fc_" + uuid4().hex,
                        "call_id": block.call_id,
                        "name": block.name,
                        "arguments": block.arguments,
                        "status": "completed",
                    }
                )
            else:
                try:
                    arguments = json.loads(block.arguments)
                except ValueError:
                    raise ProtocolError(
                        "Upstream function arguments were not valid JSON", status=502
                    ) from None
                content.append(
                    {
                        "type": "tool_use",
                        "id": block.call_id,
                        "name": block.name,
                        "input": obj(arguments),
                    }
                )
        else:
            raise ProtocolError("Unsupported generated output block", status=502)
    total = (
        usage.input_tokens + usage.output_tokens
        if usage.input_tokens is not None and usage.output_tokens is not None
        else None
    )
    if protocol == "openai-chat":
        message: JsonObject = {"role": "assistant", "content": "".join(texts) or None}
        if calls:
            message["tool_calls"] = calls
        if reasoning:
            message["reasoning_content"] = "".join(reasoning)
        return {
            "id": identifier,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": message, "finish_reason": response.finish_reason}],
            "usage": {
                "prompt_tokens": usage.input_tokens,
                "completion_tokens": usage.output_tokens,
                "total_tokens": total,
                "completion_tokens_details": {"reasoning_tokens": usage.reasoning_tokens},
                "prompt_tokens_details": {"cached_tokens": usage.cached_input_tokens},
            },
        }
    if protocol == "anthropic":
        return {
            "id": identifier,
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": content,
            "stop_reason": {
                "stop": "end_turn",
                "length": "max_tokens",
                "tool_calls": "tool_use",
            }.get(response.finish_reason, "end_turn"),
            "stop_sequence": None,
            "usage": {
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_read_input_tokens": usage.cached_input_tokens,
            },
        }
    return {
        "id": identifier,
        "object": "response",
        "created_at": int(time.time()),
        "status": "incomplete" if response.finish_reason == "length" else "completed",
        "model": model,
        "output": content,
        "error": None,
        "incomplete_details": {"reason": "max_output_tokens"}
        if response.finish_reason == "length"
        else None,
        "usage": {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": total,
            "input_tokens_details": {"cached_tokens": usage.cached_input_tokens},
            "output_tokens_details": {"reasoning_tokens": usage.reasoning_tokens},
        },
    }
