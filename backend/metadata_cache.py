"""Local snapshots of public model metadata, independent of provider authentication."""

import asyncio
import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic

import httpx
from pydantic import TypeAdapter

_OBJECT = TypeAdapter(dict[str, object])
_FETCH_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
_MAX_CATALOG_BYTES = 16 * 1024 * 1024
REFRESH_INTERVAL = timedelta(hours=1)


class MetadataCache[T](ABC):
    """Share concurrent refreshes and retain the last usable snapshot on failure."""

    def __init__(self, path: Path, client: httpx.AsyncClient, url: str) -> None:
        self.path = path
        self.client = client
        self.url = url
        self._snapshot: T | None = None
        self._lock = asyncio.Lock()
        self._retry_at = 0.0

    @abstractmethod
    def _compact(self, payload: dict[str, object], fetched_at: str) -> dict[str, object]: ...

    @abstractmethod
    def _decode(self, doc: dict[str, object]) -> T: ...

    def load(self) -> T | None:
        if self._snapshot is None:
            try:
                self._snapshot = self._decode(_OBJECT.validate_json(self.path.read_bytes()))
            except OSError, ValueError:
                return None
        return self._snapshot

    async def refresh(self) -> T:
        # Build a standalone request so client cookies, query parameters and auth stay local.
        request = httpx.Request("GET", self.url, extensions={"timeout": _FETCH_TIMEOUT.as_dict()})
        response = await self.client.send(request, auth=None, follow_redirects=False, stream=True)
        try:
            response.raise_for_status()
            content = bytearray()
            async for chunk in response.aiter_bytes():
                if len(content) + len(chunk) > _MAX_CATALOG_BYTES:
                    raise ValueError("Public model catalog exceeded size limit")
                content.extend(chunk)
        finally:
            await response.aclose()
        doc = self._compact(_OBJECT.validate_json(content), datetime.now(UTC).isoformat())
        snapshot = self._decode(doc)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".json.tmp")
        temp.write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        temp.replace(self.path)
        self._snapshot = snapshot
        return snapshot

    async def _ensure(self, needs_refresh: Callable[[T], bool]) -> T | None:
        async with self._lock:
            current = self.load()
            if monotonic() < self._retry_at or (current is not None and not needs_refresh(current)):
                return current
            self._retry_at = monotonic() + REFRESH_INTERVAL.total_seconds()
            try:
                return await self.refresh()
            except OSError, ValueError, httpx.HTTPError:
                return current
