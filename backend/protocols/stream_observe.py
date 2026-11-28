"""Non-invasive observation of native SSE; forwarding retains original bytes."""

from backend.providers.registry import Protocol

from .ir import JsonObject, ProtocolError, Usage
from .sse import SSEDecoder, SSEFrame
from .stream_decode import object_data
from .stream_types import merge_usage, usage_from


class NativeObserver:
    def __init__(self, protocol: Protocol) -> None:
        self.protocol: Protocol = protocol
        self.usage = Usage()
        self.terminal = False
        self.error = False
        self.response_id: str | None = None
        self.response_snapshot: JsonObject | None = None
        self._frames = SSEDecoder()

    def _observe(self, frame: SSEFrame) -> None:
        if frame.data == "[DONE]":
            return
        try:
            payload = object_data(frame)
        except ProtocolError:
            return
        self.error |= bool(payload.get("error")) or payload.get("type") in {
            "error",
            "response.failed",
        }
        identifier = payload.get("id")
        if isinstance(identifier, str):
            self.response_id = identifier
        kind = payload.get("type")
        body = payload
        if self.protocol == "openai-responses":
            value = payload.get("response")
            if isinstance(value, dict):
                body = value
                identifier = body.get("id")
                if isinstance(identifier, str):
                    self.response_id = identifier
                if kind in {"response.completed", "response.incomplete", "response.failed"}:
                    self.response_snapshot = body
                    self.terminal = True
            if kind == "response.failed":
                self.terminal = True
        elif self.protocol == "anthropic":
            value = payload.get("message")
            if kind == "message_start" and isinstance(value, dict):
                body = value
            if kind == "message_stop":
                self.terminal = True
        elif self.protocol == "openai-chat":
            choices = payload.get("choices")
            if isinstance(choices, list):
                for choice in choices:
                    if isinstance(choice, dict) and choice.get("finish_reason"):
                        self.terminal = True
                        self.error |= choice.get("finish_reason") == "error"
        else:
            candidates = payload.get("candidates")
            if isinstance(candidates, list):
                self.terminal |= any(
                    isinstance(row, dict) and bool(row.get("finishReason")) for row in candidates
                )
        self.usage = merge_usage(self.usage, usage_from(self.protocol, body))

    def feed(self, data: bytes) -> None:
        try:
            for frame in self._frames.feed(data):
                self._observe(frame)
        except ProtocolError:
            self.error = True

    def finish(self) -> None:
        try:
            for frame in self._frames.finish():
                self._observe(frame)
        except ProtocolError:
            self.error = True
