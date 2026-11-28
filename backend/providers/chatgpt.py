"""Required subscription wire compatibility, adapted from OpenCodex (MIT; root notices).

Unlike the reference policy, explicit unsupported generation intent is rejected,
never silently removed. The gateway handles local continuation before this boundary.
"""

from copy import deepcopy
from hashlib import sha256

from backend.protocols.ir import JsonObject, ProtocolError


def subscription_body(body: JsonObject, *, installation_id: str | None = None) -> JsonObject:
    value = deepcopy(body)
    unsupported = (
        "max_output_tokens",
        "max_completion_tokens",
        "temperature",
        "top_p",
        "stop",
        "user",
        "safety_identifier",
        "truncation",
        "prompt_cache_options",
        "prompt_cache_retention",
        "conversation",
        "prompt",
    )
    for name in unsupported:
        if value.get(name) is not None:
            raise ProtocolError(f"ChatGPT subscription cannot express explicit {name}.")
        value.pop(name, None)
    if value.get("background"):
        raise ProtocolError("Background generation is not supported by the ChatGPT subscription.")
    if value.get("previous_response_id"):
        raise ProtocolError("Subscription continuation must be resolved by Ferry before sending.")
    value.pop("background", None)
    value.pop("previous_response_id", None)
    value.update(store=False, stream=True)
    instructions = value.get("instructions", "")
    if instructions is None:
        instructions = ""
    if not isinstance(instructions, str):
        raise ProtocolError("Subscription instructions must be text.")
    items = value.get("input", [])
    if isinstance(items, str):
        items = [{"role": "user", "content": items}]
    if not isinstance(items, list):
        raise ProtocolError("Subscription input must be text or an item list.")
    preserved = []
    system_text = []
    occupied: set[str] = set()
    for item in items:
        if isinstance(item, dict):
            call_id = item.get("call_id")
            if isinstance(call_id, str) and len(call_id) <= 64:
                occupied.add(call_id)
    aliases: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ProtocolError("Subscription input items must be objects.")
        if item.get("type") == "item_reference":
            raise ProtocolError("Subscription item references require unavailable server state.")
        if item.get("type", "message") == "message" and item.get("role") == "system":
            content = item.get("content", "")
            if isinstance(content, str):
                system_text.append(content)
            elif isinstance(content, list):
                pieces = []
                for block in content:
                    if (
                        not isinstance(block, dict)
                        or block.get("type") not in {"text", "input_text"}
                        or not isinstance(block.get("text"), str)
                    ):
                        raise ProtocolError(
                            "Subscription system instructions must contain only text."
                        )
                    pieces.append(block["text"])
                system_text.append("".join(pieces))
            else:
                raise ProtocolError("Subscription system instructions must contain only text.")
            continue
        original = item.get("call_id")
        if isinstance(original, str) and len(original) > 64:
            if original not in aliases:
                salt = 0
                while True:
                    source = original if salt == 0 else f"{original}\0{salt}"
                    alias = "call_ferry_" + sha256(source.encode()).hexdigest()[:53]
                    if alias not in occupied:
                        break
                    salt += 1
                occupied.add(alias)
                aliases[original] = alias
            item["call_id"] = aliases[original]
        # Item IDs are upstream resources, not call/result correlation identifiers.
        item.pop("id", None)
        preserved.append(item)
    value["input"] = preserved
    value["instructions"] = "\n\n".join([instructions, *system_text]).strip()
    metadata = value.get("client_metadata")
    if isinstance(metadata, dict):
        if "x-codex-turn-state" in metadata:
            raise ProtocolError("Unbound ChatGPT turn state cannot be replayed.")
        metadata.pop("x-oai-attestation", None)
        if "x-codex-installation-id" in metadata:
            if installation_id is None:
                metadata.pop("x-codex-installation-id")
            else:
                metadata["x-codex-installation-id"] = installation_id
    return value
