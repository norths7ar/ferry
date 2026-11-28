"""Bounded, target-bound Responses continuation; never persisted with observations."""

import json
import time
from collections import OrderedDict
from copy import deepcopy
from dataclasses import asdict, dataclass

from pydantic import JsonValue

from backend.protocols.ir import JsonObject, Message, ProtocolError


@dataclass(frozen=True, slots=True)
class Binding:
    provider_id: str
    model_id: str
    destination: str
    identity: str


@dataclass(slots=True)
class Entry:
    items: list[JsonValue]
    expires: float
    size: int
    ir_messages: list[Message] | None = None


def input_items(value: JsonValue | None) -> list[JsonValue]:
    if value is None:
        return []
    if isinstance(value, str):
        return [{"role": "user", "content": value}]
    if isinstance(value, list):
        return deepcopy(value)
    raise ProtocolError("Responses input must be text or an item list", code="invalid_request")


class ResponseHistory:
    def __init__(
        self, *, capacity: int = 128, ttl: float = 1800, max_bytes: int = 16 * 1024 * 1024
    ):
        self.capacity = capacity
        self.ttl = ttl
        self.max_bytes = max_bytes
        self._entries: OrderedDict[tuple[str, Binding], Entry] = OrderedDict()
        self._size = 0

    def clear(self) -> None:
        self._entries.clear()
        self._size = 0

    def _remove(self, key: tuple[str, Binding]) -> None:
        self._size -= self._entries.pop(key).size

    def _expire(self) -> None:
        now = time.monotonic()
        for key, value in list(self._entries.items()):
            if value.expires <= now:
                self._remove(key)

    def expand(self, body: JsonObject, binding: Binding) -> JsonObject:
        value = deepcopy(body)
        previous = value.pop("previous_response_id", None)
        if previous is None:
            return value
        if not isinstance(previous, str) or not previous:
            raise ProtocolError(
                "previous_response_id must be a nonempty string", code="invalid_request"
            )
        self._expire()
        key = previous, binding
        entry = self._entries.get(key)
        if entry is None:
            raise ProtocolError(
                "Continuation is unavailable, expired, or belongs to another target/account",
                code="continuation_not_found",
                status=404,
            )
        self._entries.move_to_end(key)
        value["input"] = deepcopy(entry.items) + input_items(value.get("input"))
        return value

    def ir_messages(self, response_id: str, binding: Binding) -> list[Message] | None:
        self._expire()
        entry = self._entries.get((response_id, binding))
        return deepcopy(entry.ir_messages) if entry is not None else None

    def save(
        self,
        response_id: str,
        binding: Binding,
        request: JsonObject,
        response: JsonObject,
        *,
        ir_messages: list[Message] | None = None,
    ) -> None:
        if request.get("store") is False or response.get("status") not in {None, "completed"}:
            return
        output = response.get("output")
        if not isinstance(output, list):
            return
        items = input_items(request.get("input")) + deepcopy(output)
        size = len(json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode())
        if ir_messages is not None:
            size += len(
                json.dumps(
                    [asdict(message) for message in ir_messages], ensure_ascii=False
                ).encode()
            )
        if size > self.max_bytes:
            return
        self._expire()
        key = response_id, binding
        if key in self._entries:
            self._remove(key)
        self._entries[key] = Entry(items, time.monotonic() + self.ttl, size, deepcopy(ir_messages))
        self._size += size
        while len(self._entries) > self.capacity or self._size > self.max_bytes:
            self._remove(next(iter(self._entries)))
