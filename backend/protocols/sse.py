"""Incremental SSE framing, independent of HTTP chunk and UTF-8 boundaries.

Framing behavior informed by OpenCodex protocols/sse.py (MIT; THIRD_PARTY_NOTICES.md).
"""

import codecs
import json
from dataclasses import dataclass

from .ir import JsonObject, ProtocolError


@dataclass(frozen=True, slots=True)
class SSEFrame:
    data: str
    event: str | None = None


class SSEDecoder:
    def __init__(self) -> None:
        self._decoder = codecs.getincrementaldecoder("utf-8")()
        self._buffer = ""
        self._lines: list[str] = []
        self._event: str | None = None

    def _line(self, line: str) -> SSEFrame | None:
        if not line:
            frame = SSEFrame("\n".join(self._lines), self._event) if self._lines else None
            self._lines = []
            self._event = None
            return frame
        field, _, value = line.partition(":")
        if value.startswith(" "):
            value = value[1:]
        if field == "data":
            self._lines.append(value)
        elif field == "event":
            self._event = value
        return None

    def feed(self, data: bytes, *, final: bool = False) -> list[SSEFrame]:
        try:
            self._buffer += self._decoder.decode(data, final=final)
        except UnicodeError:
            raise ProtocolError(
                "Upstream SSE is not valid UTF-8", status=502, code="invalid_stream"
            ) from None
        frames: list[SSEFrame] = []
        while True:
            positions = [index for char in ("\r", "\n") if (index := self._buffer.find(char)) >= 0]
            if not positions:
                break
            index = min(positions)
            if self._buffer[index:] == "\r" and not final:
                break
            separator = 2 if self._buffer[index : index + 2] == "\r\n" else 1
            line, self._buffer = self._buffer[:index], self._buffer[index + separator :]
            frame = self._line(line)
            if frame is not None:
                frames.append(frame)
        if final:
            if self._buffer:
                self._line(self._buffer)
                self._buffer = ""
            frame = self._line("")
            if frame is not None:
                frames.append(frame)
        return frames

    def finish(self) -> list[SSEFrame]:
        return self.feed(b"", final=True)


def sse(data: JsonObject, event: str | None = None) -> bytes:
    prefix = f"event: {event}\n" if event else ""
    return (
        prefix + "data: " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n\n"
    ).encode()
