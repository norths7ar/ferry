"""Discover a complete provider directory, then merge persistent metadata sources."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import asdict

from backend.models_dev import ModelsDevCache, patch_from_entry
from backend.providers import ModelDiscovery
from backend.providers.openai_metadata import CodexCatalogCache, openai_patch
from backend.providers.selection import recommended
from backend.storage import MetadataPatch, ModelRecord, ProviderRecord, Storage


class ModelCatalog:
    def __init__(
        self,
        storage: Storage,
        discovery: ModelDiscovery,
        models_dev: ModelsDevCache | None = None,
        codex_catalog: CodexCatalogCache | None = None,
    ) -> None:
        self.storage = storage
        self.discovery = discovery
        self.models_dev = models_dev
        self.codex_catalog = codex_catalog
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
            ids = {model.native_model_id for model in discovered}
            use_codex = provider.kind in {"openai", "chatgpt"}
            async with asyncio.TaskGroup() as tasks:
                dev_task = (
                    tasks.create_task(self.models_dev.ensure_fresh(provider.kind, ids))
                    if ids and self.models_dev
                    else None
                )
                codex_task = (
                    tasks.create_task(
                        self.codex_catalog.ensure_fresh(subscription=provider.kind == "chatgpt")
                    )
                    if ids and use_codex and self.codex_catalog
                    else None
                )
            snapshot = dev_task.result() if dev_task else None
            catalog = codex_task.result() if codex_task else None
            # An endpoint or account connection edited while discovery waited is not the
            # same directory. Do not persist its late result under the updated connection.
            if (
                self.storage.providers.get(provider_id) != provider
                or self._identity(provider) != identity
            ):
                raise ValueError("Provider changed during model discovery; refresh again")
            existing = self.storage.models.list(provider_id)
            known = {model.native_model_id for model in existing}
            first = not any(
                self.storage.models.sources(model.route_id).listed is not None for model in existing
            )
            defaults = (
                recommended(
                    provider.kind,
                    {model.native_model_id for model in discovered if model.visible is not False},
                )
                if first
                else set()
            )
            patches: dict[str, MetadataPatch] = {}
            dev: dict[str, MetadataPatch] = {}
            openai: dict[str, MetadataPatch] = {}
            allow_protocol = provider.kind not in {"chatgpt", "google-ai-studio"}
            for model in discovered:
                values = asdict(model)
                values.pop("native_model_id")
                # Initialize visibility once. Subsequent refreshes preserve the saved choice.
                if model.native_model_id in known:
                    values.pop("visible")
                elif model.native_model_id not in defaults:
                    values["visible"] = False
                discovered_fields = {
                    key: value for key, value in values.items() if value is not None
                }
                key = model.native_model_id
                patches[key] = MetadataPatch.model_validate(discovered_fields)
                if snapshot is not None:
                    entry = snapshot.lookup(provider.kind, key)
                    if entry is not None:
                        dev[key] = patch_from_entry(entry, allow_protocol=allow_protocol)
                if provider.kind == "openai" and provider.protocol == "openai-responses":
                    openai[key] = openai_patch(key)
            return self.storage.models.refresh(
                provider_id,
                patches,
                models_dev=dev if snapshot is not None else None,
                codex=catalog if use_codex else {},
                openai=openai,
            )
