"""Retain target-bound function signatures without exposing them to foreign protocols."""

import json
import time
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass

from backend.protocols.ir import ProtocolError, RequestIR, ResponseIR, ToolCallBlock

from .history import Binding


@dataclass(slots=True)
class SignedCall:
    block: ToolCallBlock
    expires: float
    size: int


def _arguments(value: str) -> object:
    try:
        return json.loads(value)
    except ValueError:
        return value


class OpaqueCalls:
    def __init__(self, *, capacity: int = 128, ttl: float = 1800, max_bytes: int = 4 * 1024 * 1024):
        self.capacity = capacity
        self.ttl = ttl
        self.max_bytes = max_bytes
        self._entries: OrderedDict[tuple[Binding, str], SignedCall] = OrderedDict()
        self._size = 0

    def clear(self) -> None:
        self._entries.clear()
        self._size = 0

    def _remove(self, key: tuple[Binding, str]) -> None:
        self._size -= self._entries.pop(key).size

    def _expire(self) -> None:
        for key, entry in list(self._entries.items()):
            if entry.expires <= time.monotonic():
                self._remove(key)

    def save(self, binding: Binding, response: ResponseIR) -> None:
        self._expire()
        for block in response.blocks:
            if not isinstance(block, ToolCallBlock) or not block.signature:
                continue
            key = binding, block.call_id
            if key in self._entries:
                self._remove(key)
            size = len((block.call_id + block.name + block.arguments + block.signature).encode())
            if size > self.max_bytes:
                continue
            self._entries[key] = SignedCall(deepcopy(block), time.monotonic() + self.ttl, size)
            self._size += size
        while len(self._entries) > self.capacity or self._size > self.max_bytes:
            self._remove(next(iter(self._entries)))

    def restore(self, binding: Binding, request: RequestIR) -> None:
        self._expire()
        for message in request.messages:
            for block in message.blocks:
                if not isinstance(block, ToolCallBlock):
                    continue
                key = binding, block.call_id
                entry = self._entries.get(key)
                if entry is None:
                    if any(call_id == block.call_id for _, call_id in self._entries):
                        raise ProtocolError(
                            "Function signature belongs to another target/account",
                            code="opaque_state_mismatch",
                        )
                    continue
                original = entry.block
                if original.name != block.name or _arguments(original.arguments) != _arguments(
                    block.arguments
                ):
                    raise ProtocolError(
                        "Signed function call was modified", code="opaque_state_mismatch"
                    )
                block.signature = original.signature
                block.source = original.source
                self._entries.move_to_end(key)
