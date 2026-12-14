"""Strict request adapters into and out of the common conversation IR.

No pairwise conversion or generation policy lives here.
"""

from __future__ import annotations

import json

from pydantic import JsonValue

from backend.providers.registry import Protocol

from .ir import (
    Block,
    ImageBlock,
    JsonObject,
    Message,
    ProtocolError,
    ReasoningBlock,
    RequestIR,
    Role,
    TextBlock,
    Tool,
    ToolCallBlock,
    ToolResultBlock,
)

OPENAI_EFFORTS = frozenset({"none", "minimal", "low", "medium", "high", "xhigh", "max"})
GOOGLE_EFFORTS = frozenset({"minimal", "low", "medium", "high"})
ANTHROPIC_ADAPTIVE_EFFORTS = frozenset({"low", "medium", "high", "max"})


def responses_efforts(protocol: str) -> frozenset[str]:
    """Fixed Responses effort values that have a lossless target representation."""
    if protocol == "google-genai":
        return GOOGLE_EFFORTS
    if protocol == "anthropic":
        return ANTHROPIC_ADAPTIVE_EFFORTS | {"none"}
    return OPENAI_EFFORTS


def obj(value: JsonValue, label: str = "object") -> JsonObject:
    if not isinstance(value, dict):
        raise ProtocolError(f"Expected {label} object", code="invalid_request")
    return value


def seq(value: JsonValue, label: str = "array") -> list[JsonValue]:
    if not isinstance(value, list):
        raise ProtocolError(f"Expected {label} array", code="invalid_request")
    return value


def text(value: JsonValue, label: str = "text") -> str:
    if not isinstance(value, str):
        raise ProtocolError(f"Expected {label} string", code="invalid_request")
    return value


def role_value(value: JsonValue) -> Role:
    for role in ("system", "developer", "user", "assistant", "tool"):
        if value == role:
            return role
    raise ProtocolError("Unsupported message role")


def fields(value: JsonObject, allowed: set[str], label: str) -> None:
    extra = value.keys() - allowed
    if extra:
        raise ProtocolError(f"Unsupported {label} field: {sorted(extra)[0]}")


def image_url(url: str, detail: str | None = None) -> ImageBlock:
    if url.startswith("data:"):
        header, separator, data = url.partition(",")
        if not separator or not header.endswith(";base64"):
            raise ProtocolError("Images require base64 data URLs or HTTP(S) URLs")
        return ImageBlock(media_type=header[5:-7], data=data, detail=detail)
    if not url.startswith(("http://", "https://")):
        raise ProtocolError("Image URL must use HTTP(S) or base64 data")
    return ImageBlock(url=url, detail=detail)


def _content(value: JsonValue, protocol: Protocol) -> list[Block]:
    if value is None:
        return []
    if isinstance(value, str):
        return [TextBlock(value)]
    blocks: list[Block] = []
    for raw in seq(value, "message content"):
        part = obj(raw, "content block")
        kind = part.get("type")
        if kind in {"text", "input_text", "output_text"}:
            fields(part, {"type", "text", "annotations"}, "text block")
            if part.get("annotations"):
                raise ProtocolError("Annotated text cannot be translated across protocols")
            blocks.append(TextBlock(text(part.get("text"))))
        elif kind == "image_url":
            fields(part, {"type", "image_url"}, "image block")
            image = obj(part.get("image_url"))
            fields(image, {"url", "detail"}, "image URL")
            detail = image.get("detail")
            blocks.append(image_url(text(image.get("url")), text(detail) if detail else None))
        elif kind == "input_image":
            fields(part, {"type", "image_url", "detail"}, "input image")
            detail = part.get("detail")
            blocks.append(image_url(text(part.get("image_url")), text(detail) if detail else None))
        elif kind == "image" and protocol == "anthropic":
            fields(part, {"type", "source"}, "image block")
            source = obj(part.get("source"))
            if source.get("type") == "base64":
                fields(source, {"type", "media_type", "data"}, "image source")
                blocks.append(
                    ImageBlock(
                        media_type=text(source.get("media_type")), data=text(source.get("data"))
                    )
                )
            elif source.get("type") == "url":
                fields(source, {"type", "url"}, "image source")
                blocks.append(image_url(text(source.get("url"))))
            else:
                raise ProtocolError("Unsupported image source")
        elif kind == "tool_use" and protocol == "anthropic":
            fields(part, {"type", "id", "name", "input"}, "function call")
            arguments = obj(part.get("input", {}), "function arguments")
            blocks.append(
                ToolCallBlock(text(part.get("id")), text(part.get("name")), json.dumps(arguments))
            )
        elif kind == "tool_result" and protocol == "anthropic":
            fields(part, {"type", "tool_use_id", "content", "is_error"}, "function result")
            content = _content(part.get("content", ""), protocol)
            if any(not isinstance(block, TextBlock) for block in content):
                raise ProtocolError("Cross-protocol tool results currently require text")
            blocks.append(
                ToolResultBlock(
                    text(part.get("tool_use_id")),
                    "".join(block.text for block in content if isinstance(block, TextBlock)),
                    is_error=part.get("is_error") is True,
                )
            )
        elif kind in {"thinking", "redacted_thinking"} and protocol == "anthropic":
            fields(part, {"type", "thinking", "signature", "data"}, "thinking block")
            signature = part.get("signature") or part.get("data")
            blocks.append(
                ReasoningBlock(
                    text(part.get("thinking", "")),
                    text(signature) if signature else None,
                    protocol,
                    redacted=kind == "redacted_thinking",
                )
            )
        else:
            raise ProtocolError("Unsupported cross-protocol content block")
    return blocks


def _tools(body: JsonObject, protocol: Protocol) -> list[Tool]:
    result: list[Tool] = []
    for raw in seq(body.get("tools", []), "tools"):
        tool = obj(raw, "tool")
        if protocol == "openai-chat":
            fields(tool, {"type", "function"}, "tool")
            if tool.get("type") != "function":
                raise ProtocolError("Only ordinary function tools can cross protocols")
            tool = obj(tool.get("function"))
        elif protocol == "openai-responses":
            if tool.get("type") != "function":
                raise ProtocolError("Only ordinary function tools can cross protocols")
        elif tool.get("type") not in {None, "custom"}:
            raise ProtocolError("Only ordinary function tools can cross protocols")
        fields(
            tool,
            {"type", "name", "description", "parameters", "input_schema", "strict"},
            "function tool",
        )
        description = tool.get("description")
        strict = tool.get("strict")
        if strict is not None and not isinstance(strict, bool):
            raise ProtocolError("Function strict must be boolean", code="invalid_request")
        result.append(
            Tool(
                text(tool.get("name")),
                obj(
                    tool.get(
                        "input_schema" if protocol == "anthropic" else "parameters",
                        {"type": "object", "properties": {}},
                    )
                ),
                text(description) if description is not None else None,
                strict,
            )
        )
    return result


def _choice(value: JsonValue, protocol: Protocol) -> tuple[str | None, bool | None]:
    if value is None:
        return None, None
    if isinstance(value, str):
        if value not in {"auto", "none", "required"}:
            raise ProtocolError("Unsupported tool choice")
        return value, None
    choice = obj(value, "tool choice")
    if protocol == "anthropic":
        fields(choice, {"type", "name", "disable_parallel_tool_use"}, "tool choice")
        kind = choice.get("type")
        parallel = None
        if "disable_parallel_tool_use" in choice:
            if not isinstance(choice["disable_parallel_tool_use"], bool):
                raise ProtocolError("disable_parallel_tool_use must be boolean")
            parallel = not choice["disable_parallel_tool_use"]
        if kind == "tool":
            return "function:" + text(choice.get("name")), parallel
        if kind in {"auto", "none", "any"}:
            return "required" if kind == "any" else str(kind), parallel
    else:
        fields(choice, {"type", "function", "name"}, "tool choice")
        if choice.get("type") == "function":
            function = obj(choice.get("function", {})) if protocol == "openai-chat" else choice
            return "function:" + text(function.get("name")), None
    raise ProtocolError("Unsupported tool choice")


def parse_request(protocol: Protocol, body: JsonObject) -> RequestIR:
    if protocol == "google-genai":
        raise ProtocolError("Google GenAI is outbound-only")
    common = {"model", "stream", "tools", "tool_choice", "temperature", "top_p"}
    permitted = {
        "openai-chat": {
            "messages",
            "max_tokens",
            "max_completion_tokens",
            "stop",
            "reasoning_effort",
            "parallel_tool_calls",
            "stream_options",
            "n",
        },
        "openai-responses": {
            "input",
            "instructions",
            "max_output_tokens",
            "reasoning",
            "parallel_tool_calls",
            "store",
        },
        "anthropic": {
            "messages",
            "system",
            "max_tokens",
            "stop_sequences",
            "thinking",
            "output_config",
        },
    }
    fields(body, common | permitted[protocol], "request")
    if body.get("n", 1) != 1:
        raise ProtocolError("Cross-protocol generation supports one candidate")
    if body.get("store") is True:
        raise ProtocolError("Cross-protocol server-side storage is unavailable; use store=false")
    stream_options = obj(body.get("stream_options", {}))
    fields(stream_options, {"include_usage"}, "stream options")
    if "stream" in body and not isinstance(body["stream"], bool):
        raise ProtocolError("stream must be boolean", code="invalid_request")
    messages: list[Message] = []
    if protocol == "openai-responses":
        if "instructions" in body:
            messages.append(Message("system", [TextBlock(text(body["instructions"]))]))
        value = body.get("input", [])
        if isinstance(value, str):
            messages.append(Message("user", [TextBlock(value)]))
        else:
            for raw in seq(value, "input"):
                item = obj(raw, "input item")
                kind = item.get("type", "message")
                if kind == "message":
                    fields(item, {"type", "role", "content", "id", "status"}, "input message")
                    role = item.get("role")
                    if role not in {"system", "developer", "user", "assistant"}:
                        raise ProtocolError("Unsupported message role")
                    messages.append(
                        Message(role_value(role), _content(item.get("content"), protocol))
                    )
                elif kind == "function_call":
                    fields(
                        item,
                        {"type", "id", "status", "call_id", "name", "arguments"},
                        "function call",
                    )
                    messages.append(
                        Message(
                            "assistant",
                            [
                                ToolCallBlock(
                                    text(item.get("call_id")),
                                    text(item.get("name")),
                                    text(item.get("arguments")),
                                )
                            ],
                        )
                    )
                elif kind == "function_call_output":
                    fields(item, {"type", "id", "status", "call_id", "output"}, "function output")
                    messages.append(
                        Message(
                            "tool",
                            [ToolResultBlock(text(item.get("call_id")), text(item.get("output")))],
                        )
                    )
                elif kind == "reasoning":
                    fields(
                        item,
                        {"type", "id", "summary", "encrypted_content", "status"},
                        "reasoning item",
                    )
                    summary = []
                    for raw_summary in seq(item.get("summary", [])):
                        summary_item = obj(raw_summary)
                        fields(summary_item, {"type", "text"}, "reasoning summary")
                        if summary_item.get("type") != "summary_text":
                            raise ProtocolError("Unsupported reasoning summary")
                        summary.append(text(summary_item.get("text")))
                    encrypted = item.get("encrypted_content")
                    messages.append(
                        Message(
                            "assistant",
                            [
                                ReasoningBlock(
                                    "".join(summary),
                                    text(encrypted) if encrypted else None,
                                    protocol,
                                )
                            ],
                        )
                    )
                else:
                    raise ProtocolError("Unsupported Responses input item")
    else:
        if protocol == "anthropic" and "system" in body:
            messages.append(Message("system", _content(body["system"], protocol)))
        for raw in seq(body.get("messages", []), "messages"):
            item = obj(raw, "message")
            allowed = {"role", "content"}
            if protocol == "openai-chat":
                allowed |= {"tool_calls", "tool_call_id", "reasoning_content"}
            fields(item, allowed, "message")
            role = item.get("role")
            if role not in {"system", "developer", "user", "assistant", "tool"}:
                raise ProtocolError("Unsupported message role")
            if protocol == "anthropic" and role not in {"user", "assistant"}:
                raise ProtocolError("Anthropic messages require user or assistant roles")
            if role == "tool":
                blocks: list[Block] = [
                    ToolResultBlock(text(item.get("tool_call_id")), text(item.get("content")))
                ]
            else:
                blocks = _content(item.get("content"), protocol)
            if "reasoning_content" in item:
                blocks.insert(0, ReasoningBlock(text(item["reasoning_content"]), source=protocol))
            for raw_call in seq(item.get("tool_calls", [])):
                call = obj(raw_call)
                fields(call, {"type", "id", "function"}, "tool call")
                if call.get("type") != "function":
                    raise ProtocolError("Unsupported tool call type")
                function = obj(call.get("function"))
                fields(function, {"name", "arguments"}, "function call")
                blocks.append(
                    ToolCallBlock(
                        text(call.get("id")),
                        text(function.get("name")),
                        text(function.get("arguments")),
                    )
                )
            messages.append(Message(role_value(role), blocks))
    if protocol == "openai-responses":
        # Responses items are content boundaries, not separate conversation turns.
        # Parallel function calls must share an assistant turn before their results.
        turns: list[Message] = []
        for message in messages:
            if turns and message.role in {"assistant", "tool"} and turns[-1].role == message.role:
                turns[-1].blocks.extend(message.blocks)
            else:
                turns.append(message)
        messages = turns
    choice, choice_parallel = _choice(body.get("tool_choice"), protocol)
    request = RequestIR(
        messages,
        _tools(body, protocol),
        stream=body.get("stream") is True,
        source=protocol,
        tool_choice=choice,
        parallel_tool_calls=choice_parallel,
    )
    for key in ("temperature", "top_p"):
        value = body.get(key)
        if value is not None:
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ProtocolError(f"{key} must be numeric", code="invalid_request")
            setattr(request, key, float(value))
    length_keys = ("max_tokens", "max_completion_tokens", "max_output_tokens")
    lengths = [body[key] for key in length_keys if key in body and body[key] is not None]
    if len(lengths) > 1:
        raise ProtocolError("Specify only one output-length field")
    if lengths:
        maximum = lengths[0]
        if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum <= 0:
            raise ProtocolError("Output length must be a positive integer", code="invalid_request")
        request.max_output_tokens = maximum
    stop = body.get("stop_sequences" if protocol == "anthropic" else "stop")
    if stop is not None:
        request.stop = [stop] if isinstance(stop, str) else [text(value) for value in seq(stop)]
    parallel = body.get("parallel_tool_calls")
    if parallel is not None:
        if not isinstance(parallel, bool):
            raise ProtocolError("parallel_tool_calls must be boolean")
        request.parallel_tool_calls = parallel
    if protocol == "openai-chat" and body.get("reasoning_effort") is not None:
        request.reasoning_effort = text(body["reasoning_effort"])
    elif protocol == "openai-responses" and "reasoning" in body:
        reasoning = obj(body["reasoning"])
        fields(reasoning, {"effort"}, "reasoning")
        if reasoning.get("effort") is not None:
            request.reasoning_effort = text(reasoning["effort"])
    elif protocol == "anthropic":
        thinking = obj(body.get("thinking", {}))
        fields(thinking, {"type", "budget_tokens"}, "thinking")
        if thinking.get("type") == "enabled":
            budget = thinking.get("budget_tokens")
            if isinstance(budget, bool) or not isinstance(budget, int) or budget <= 0:
                raise ProtocolError("Thinking budget must be a positive integer")
            request.reasoning_budget = budget
        elif thinking.get("type") == "disabled":
            request.reasoning_effort = "none"
        elif thinking.get("type") == "adaptive":
            request.reasoning_effort = "auto"
        elif thinking:
            raise ProtocolError("Unsupported thinking configuration")
        output_config = obj(body.get("output_config", {}))
        fields(output_config, {"effort"}, "output config")
        if output_config.get("effort") is not None:
            if request.reasoning_budget is not None:
                raise ProtocolError("Cannot combine a reasoning budget with an effort level")
            request.reasoning_effort = text(output_config["effort"])
    return request


def _image(block: ImageBlock, protocol: Protocol) -> JsonObject:
    if block.detail not in {None, "auto"} and protocol in {"anthropic", "google-genai"}:
        raise ProtocolError("Image detail cannot be expressed by the target protocol")
    url = block.url or f"data:{block.media_type};base64,{block.data}"
    if protocol == "openai-chat":
        image: JsonObject = {"url": url}
        if block.detail:
            image["detail"] = block.detail
        return {"type": "image_url", "image_url": image}
    if protocol == "openai-responses":
        result: JsonObject = {"type": "input_image", "image_url": url}
        if block.detail:
            result["detail"] = block.detail
        return result
    if protocol == "anthropic":
        source: JsonObject = (
            {"type": "url", "url": block.url}
            if block.url
            else {"type": "base64", "media_type": block.media_type, "data": block.data}
        )
        return {"type": "image", "source": source}
    data: JsonObject = (
        {"fileUri": block.url} if block.url else {"mimeType": block.media_type, "data": block.data}
    )
    if block.url and block.media_type:
        data["mimeType"] = block.media_type
    return {"fileData" if block.url else "inlineData": data}


def _arguments(value: str) -> JsonObject:
    try:
        parsed = json.loads(value)
    except ValueError:
        raise ProtocolError("Function arguments must be valid JSON objects") from None
    return obj(parsed, "function arguments")


def _flush_response_message(
    messages: list[JsonValue], role: Role, content: list[JsonValue]
) -> None:
    if content:
        messages.append({"role": role, "content": list(content)})
        content.clear()


def encode_request(protocol: Protocol, request: RequestIR, model: str) -> JsonObject:
    body: JsonObject = (
        {"model": model, "stream": request.stream} if protocol != "google-genai" else {}
    )
    messages: list[JsonValue] = []
    system: list[str] = []
    call_names: dict[str, str] = {}
    for message in request.messages:
        if message.role in {"system", "developer"} and protocol in {"anthropic", "google-genai"}:
            if any(not isinstance(block, TextBlock) for block in message.blocks):
                raise ProtocolError("Target system instructions must be text")
            system.extend(block.text for block in message.blocks if isinstance(block, TextBlock))
            continue
        content: list[JsonValue] = []
        calls: list[JsonValue] = []
        reasoning: list[str] = []

        for block in message.blocks:
            if isinstance(block, TextBlock):
                if block.signature and not (
                    protocol == "google-genai" and block.source == protocol
                ):
                    raise ProtocolError("Opaque text signatures cannot cross targets")
                kind = "output_text" if message.role == "assistant" else "input_text"
                content.append(
                    {"text": block.text}
                    if protocol == "google-genai"
                    else {
                        "type": kind if protocol == "openai-responses" else "text",
                        "text": block.text,
                    }
                )
                if block.signature:
                    obj(content[-1])["thoughtSignature"] = block.signature
            elif isinstance(block, ImageBlock):
                if message.role != "user":
                    raise ProtocolError("Cross-protocol image input requires a user message")
                content.append(_image(block, protocol))
            elif isinstance(block, ReasoningBlock):
                if block.signature and not (
                    protocol in {"google-genai", "anthropic"} and block.source == protocol
                ):
                    raise ProtocolError("Opaque reasoning state cannot be replayed across targets")
                if protocol == "google-genai" and block.source == protocol:
                    part: JsonObject = {"text": block.text, "thought": True}
                    if block.signature:
                        part["thoughtSignature"] = block.signature
                    content.append(part)
                elif protocol == "anthropic" and block.source == protocol and block.signature:
                    content.append(
                        {"type": "redacted_thinking", "data": block.signature}
                        if block.redacted
                        else {
                            "type": "thinking",
                            "thinking": block.text,
                            "signature": block.signature,
                        }
                    )
                elif protocol == "openai-chat":
                    reasoning.append(block.text)
                elif protocol == "openai-responses":
                    _flush_response_message(messages, message.role, content)
                    messages.append(
                        {
                            "type": "reasoning",
                            "summary": [{"type": "summary_text", "text": block.text}],
                        }
                    )
                else:
                    raise ProtocolError("Target cannot replay unsigned reasoning history")
            elif isinstance(block, ToolCallBlock):
                if block.signature and not (
                    protocol == "google-genai" and block.source == protocol
                ):
                    raise ProtocolError("Opaque function-call signatures cannot cross targets")
                call_names[block.call_id] = block.name
                if protocol == "openai-chat":
                    calls.append(
                        {
                            "id": block.call_id,
                            "type": "function",
                            "function": {"name": block.name, "arguments": block.arguments},
                        }
                    )
                elif protocol == "openai-responses":
                    _flush_response_message(messages, message.role, content)
                    messages.append(
                        {
                            "type": "function_call",
                            "call_id": block.call_id,
                            "name": block.name,
                            "arguments": block.arguments,
                        }
                    )
                elif protocol == "anthropic":
                    content.append(
                        {
                            "type": "tool_use",
                            "id": block.call_id,
                            "name": block.name,
                            "input": _arguments(block.arguments),
                        }
                    )
                else:
                    content.append(
                        {
                            "functionCall": {
                                "id": block.call_id,
                                "name": block.name,
                                "args": _arguments(block.arguments),
                            }
                        }
                    )
                    if block.signature:
                        obj(content[-1])["thoughtSignature"] = block.signature
            elif isinstance(block, ToolResultBlock):
                if block.is_error and protocol in {"openai-chat", "openai-responses"}:
                    raise ProtocolError(
                        "Target protocol cannot preserve the tool-result error flag"
                    )
                if protocol == "openai-chat":
                    messages.append(
                        {"role": "tool", "tool_call_id": block.call_id, "content": block.content}
                    )
                elif protocol == "openai-responses":
                    _flush_response_message(messages, message.role, content)
                    messages.append(
                        {
                            "type": "function_call_output",
                            "call_id": block.call_id,
                            "output": block.content,
                        }
                    )
                elif protocol == "anthropic":
                    content.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.call_id,
                            "content": block.content,
                            "is_error": block.is_error,
                        }
                    )
                else:
                    name = block.name or call_names.get(block.call_id)
                    if not name:
                        raise ProtocolError("Google function results require an earlier call name")
                    content.append(
                        {
                            "functionResponse": {
                                "id": block.call_id,
                                "name": name,
                                "response": {
                                    "error" if block.is_error else "output": block.content
                                },
                            }
                        }
                    )
        if protocol == "openai-chat":
            if content or calls or reasoning:
                item: JsonObject = {"role": message.role, "content": content or None}
                if calls:
                    item["tool_calls"] = calls
                if reasoning:
                    item["reasoning_content"] = "".join(reasoning)
                messages.append(item)
        elif content:
            role = "assistant" if message.role == "assistant" else "user"
            if protocol == "google-genai":
                role = "model" if role == "assistant" else "user"
                messages.append({"role": role, "parts": content})
            elif protocol == "anthropic":
                messages.append({"role": role, "content": content})
            else:
                messages.append({"role": message.role, "content": content})
    body[
        "input"
        if protocol == "openai-responses"
        else "contents"
        if protocol == "google-genai"
        else "messages"
    ] = messages
    if system:
        body["systemInstruction" if protocol == "google-genai" else "system"] = (
            {"parts": [{"text": "\n\n".join(system)}]}
            if protocol == "google-genai"
            else "\n\n".join(system)
        )
    declarations: list[JsonValue] = []
    for tool in request.tools:
        if tool.strict is True and protocol in {"anthropic", "google-genai"}:
            raise ProtocolError("Strict function-schema enforcement cannot map to this target")
        declaration: JsonObject = {"name": tool.name}
        if tool.description is not None:
            declaration["description"] = tool.description
        declaration[
            "input_schema"
            if protocol == "anthropic"
            else "parametersJsonSchema"
            if protocol == "google-genai"
            else "parameters"
        ] = tool.parameters
        if protocol.startswith("openai"):
            if tool.strict is not None:
                declaration["strict"] = tool.strict
            if protocol == "openai-chat":
                declaration = {"type": "function", "function": declaration}
            else:
                declaration["type"] = "function"
        declarations.append(declaration)
    if declarations:
        body["tools"] = (
            [{"functionDeclarations": declarations}] if protocol == "google-genai" else declarations
        )
    choice = request.tool_choice
    if choice is not None:
        if protocol == "google-genai":
            config: JsonObject = {
                "mode": {"auto": "AUTO", "none": "NONE", "required": "ANY"}.get(choice, "ANY")
            }
            if choice.startswith("function:"):
                config["allowedFunctionNames"] = [choice[9:]]
            body["toolConfig"] = {"functionCallingConfig": config}
        elif protocol == "anthropic":
            config = (
                {"type": "tool", "name": choice[9:]}
                if choice.startswith("function:")
                else {"type": "any" if choice == "required" else choice}
            )
            body["tool_choice"] = config
        elif choice.startswith("function:"):
            body["tool_choice"] = (
                {"type": "function", "function": {"name": choice[9:]}}
                if protocol == "openai-chat"
                else {"type": "function", "name": choice[9:]}
            )
        else:
            body["tool_choice"] = choice
    if request.parallel_tool_calls is not None:
        if protocol == "google-genai":
            raise ProtocolError("Google has no equivalent parallel_tool_calls control")
        if protocol == "anthropic":
            config = obj(body.get("tool_choice", {"type": "auto"}))
            config["disable_parallel_tool_use"] = not request.parallel_tool_calls
            body["tool_choice"] = config
        else:
            body["parallel_tool_calls"] = request.parallel_tool_calls
    generation: JsonObject = {}
    for name, google_name, value in (
        ("temperature", "temperature", request.temperature),
        ("top_p", "topP", request.top_p),
    ):
        if value is not None:
            (generation if protocol == "google-genai" else body)[
                google_name if protocol == "google-genai" else name
            ] = value
    if request.max_output_tokens is not None:
        if protocol == "google-genai":
            generation["maxOutputTokens"] = request.max_output_tokens
        else:
            body[
                "max_output_tokens"
                if protocol == "openai-responses"
                else "max_completion_tokens"
                if protocol == "openai-chat"
                else "max_tokens"
            ] = request.max_output_tokens
    elif protocol == "anthropic":
        body["max_tokens"] = (request.reasoning_budget or 0) + 1024
    if request.stop is not None:
        if protocol == "openai-responses":
            raise ProtocolError("Responses cannot express stop sequences")
        (generation if protocol == "google-genai" else body)[
            "stopSequences"
            if protocol == "google-genai"
            else "stop_sequences"
            if protocol == "anthropic"
            else "stop"
        ] = list(request.stop)
    if request.reasoning_budget is not None:
        if protocol == "anthropic":
            body["thinking"] = {"type": "enabled", "budget_tokens": request.reasoning_budget}
        elif protocol == "google-genai":
            generation["thinkingConfig"] = {
                "thinkingBudget": request.reasoning_budget,
                "includeThoughts": True,
            }
        else:
            raise ProtocolError("A numeric reasoning budget has no equivalent effort level")
    elif request.reasoning_effort is not None:
        effort = request.reasoning_effort
        if protocol == "google-genai":
            if effort not in GOOGLE_EFFORTS:
                raise ProtocolError("Reasoning effort has no equivalent Google thinking level")
            generation["thinkingConfig"] = {
                "thinkingLevel": effort.upper(),
                "includeThoughts": True,
            }
        elif protocol == "anthropic":
            if effort == "none":
                body["thinking"] = {"type": "disabled"}
            elif effort in ANTHROPIC_ADAPTIVE_EFFORTS:
                body["thinking"] = {"type": "adaptive"}
                body["output_config"] = {"effort": effort}
            elif effort == "auto":
                body["thinking"] = {"type": "adaptive"}
            else:
                raise ProtocolError("Reasoning effort has no equivalent Anthropic level")
        elif effort in OPENAI_EFFORTS:
            body["reasoning" if protocol == "openai-responses" else "reasoning_effort"] = (
                {"effort": effort} if protocol == "openai-responses" else effort
            )
        else:
            raise ProtocolError("Reasoning effort has no equivalent OpenAI level")
    if generation:
        body["generationConfig"] = generation
    return body
