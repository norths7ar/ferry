"""Discover a complete provider directory, then merge persistent metadata sources."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import asdict

from backend.providers import ModelDiscovery
from backend.storage import MetadataPatch, ModelRecord, ProviderRecord, Storage


class ModelCatalog:
    def __init__(self, storage: Storage, discovery: ModelDiscovery) -> None:
        self.storage = storage
        self.discovery = discovery
        self._locks: dict[str, asyncio.Lock] = {}

    def _identity(self, provider: ProviderRecord) -> tuple[str | None, bool]:
        if provider.kind == "chatgpt":
            status = self.discovery.outbound.chatgpt.status(provider.id)
            return status.account_id, status.logged_in
        key = self.storage.credentials.get(provider.id, "api_key") or b""
        return hashlib.sha256(key).hexdigest(), True

    async def refresh(self, provider_id: str) -> list[ModelRecord]:
        lock = self._locks.setdefault(provider_id, asyncio.Lock())
        async with lock:
            provider = self.storage.providers.get(provider_id)
            if provider is None:
                raise KeyError("Unknown provider")
            identity = self._identity(provider)
            discovered = await self.discovery.discover(provider)
            # An endpoint or account connection edited while discovery waited is not the
            # same directory. Do not persist its late result under the updated connection.
            if (
                self.storage.providers.get(provider_id) != provider
                or self._identity(provider) != identity
            ):
                raise ValueError("Provider changed during model discovery; refresh again")
            patches = {}
            for model in discovered:
                values = asdict(model)
                values.pop("native_model_id")
                patches[model.native_model_id] = MetadataPatch.model_validate(
                    {key: value for key, value in values.items() if value is not None}
                )
            return self.storage.models.refresh(provider_id, patches)
