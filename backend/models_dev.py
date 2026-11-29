"""Refreshable local model metadata cache backed by models.dev."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast

import httpx

from backend.providers.registry import PROTOCOLS, Protocol
from backend.storage import MetadataPatch

MODELS_DEV_API_URL = "https://models.dev/api.json"
CACHE_SCHEMA_VERSION = 1
STALE_AFTER_DAYS = 14
_MAX_CATALOG_BYTES = 16 * 1024 * 1024
_FETCH_TIMEOUT = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)

MatchScope = Literal["none", "provider", "cross_provider"]

_KIND_TO_CATALOG_PROVIDERS: dict[str, tuple[str, ...]] = {
    "openai": ("openai",),
    "chatgpt": ("openai",),
    "deepseek": ("deepseek",),
    "google-ai-studio": ("google",),
    "mimo": ("xiaomi", "mimo"),
    "opencode-zen": ("opencode",),
    "opencode-go": ("opencode-go", "opencode"),
}

_KNOWN_PREFIXES: tuple[str, ...] = (
    "models/",
    "openai/",
    "anthropic/",
    "google/",
    "deepseek/",
    "xiaomi/",
)

_ALLOWED_MODALITIES = frozenset({"text", "image", "audio", "video", "pdf"})


@dataclass(frozen=True, slots=True)
class ModelsDevEntry:
    model_id: str
    display_name: str = ""
    context_length: int | None = None
    input_modalities: tuple[str, ...] = ()
    protocol: Protocol | None = None
    match_scope: MatchScope = "provider"


def _as_dict(value: object) -> dict[str, object] | None:
    return cast(dict[str, object], value) if isinstance(value, dict) else None


def _get_str(obj: dict[str, object], key: str) -> str | None:
    value = obj.get(key)
    return value if isinstance(value, str) else None


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value > 0 else None


def _protocol_from_npm(npm_package: str | None) -> Protocol | None:
    """Map an explicit models.dev model-level SDK package to a Ferry outbound protocol."""
    pkg = (npm_package or "").strip().lower()
    if pkg == "@ai-sdk/anthropic":
        return "anthropic"
    if pkg in ("@ai-sdk/google", "@ai-sdk/google-vertex"):
        return "google-genai"
    if pkg == "@ai-sdk/openai":
        return "openai-responses"
    if pkg == "@ai-sdk/openai-compatible":
        return "openai-chat"
    return None


def _parse_modalities(raw: object) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    seen: list[str] = []
    for item in raw:
        if isinstance(item, str):
            cleaned = item.strip().lower()
            if cleaned in _ALLOWED_MODALITIES and cleaned not in seen:
                seen.append(cleaned)
    return tuple(seen)


def compact_models_dev_payload(
    raw_payload: dict[str, object], *, fetched_at: str
) -> dict[str, object]:
    """Distill a full models.dev/api.json payload into a compact local cache document."""
    providers_out: dict[str, object] = {}
    for provider_id, raw_provider in raw_payload.items():
        provider_obj = _as_dict(raw_provider)
        if provider_obj is None:
            continue
        models_obj = _as_dict(provider_obj.get("models"))
        if not models_obj:
            continue
        models_out: dict[str, object] = {}
        for model_key, raw_model in models_obj.items():
            model_obj = _as_dict(raw_model)
            if model_obj is None:
                continue
            model_id = (_get_str(model_obj, "id") or model_key).strip()
            if not model_id:
                continue
            limit_obj = _as_dict(model_obj.get("limit"))
            context_length = _positive_int(limit_obj.get("context") if limit_obj else None)
            modalities_obj = _as_dict(model_obj.get("modalities"))
            input_modalities = _parse_modalities(
                modalities_obj.get("input") if modalities_obj else None
            )
            # Only model-level provider.npm declarations become per-model protocol overrides.
            model_provider = _as_dict(model_obj.get("provider"))
            model_npm = _get_str(model_provider, "npm") if model_provider else None
            protocol = _protocol_from_npm(model_npm)
            name = (_get_str(model_obj, "name") or "").strip()
            if not (context_length or input_modalities or protocol or name):
                continue
            entry: dict[str, object] = {}
            if name:
                entry["name"] = name
            if context_length is not None:
                entry["context_length"] = context_length
            if input_modalities:
                entry["input_modalities"] = list(input_modalities)
            if protocol is not None:
                entry["protocol"] = protocol
            models_out[model_id] = entry
        if models_out:
            providers_out[provider_id] = models_out

    return {
        "schema_version": CACHE_SCHEMA_VERSION,
        "source": "models.dev",
        "fetched_at": fetched_at,
        "providers": providers_out,
    }


def _is_stale(fetched_at: str | None, *, now: datetime | None = None) -> bool:
    if not fetched_at:
        return True
    try:
        parsed = datetime.fromisoformat(fetched_at)
    except ValueError:
        return True
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    current = now or datetime.now(UTC)
    return current - parsed >= timedelta(days=STALE_AFTER_DAYS)


def _strip_prefix(model_id: str) -> str:
    lowered = model_id.lower()
    for prefix in _KNOWN_PREFIXES:
        if lowered.startswith(prefix):
            return model_id[len(prefix) :]
    return model_id


def _decode_entry(
    model_id: str, obj: dict[str, object], *, match_scope: MatchScope
) -> ModelsDevEntry:
    raw_proto = _get_str(obj, "protocol")
    protocol: Protocol | None = (
        next((item for item in PROTOCOLS if item == raw_proto), None)
        if match_scope == "provider" and raw_proto is not None
        else None
    )
    return ModelsDevEntry(
        model_id=model_id,
        display_name=_get_str(obj, "name") or "",
        context_length=_positive_int(obj.get("context_length")),
        input_modalities=_parse_modalities(obj.get("input_modalities")),
        protocol=protocol,
        match_scope=match_scope,
    )


class ModelsDevSnapshot:
    """In-memory indexed view of a loaded models-dev-cache.json document."""

    def __init__(self, doc: dict[str, object]) -> None:
        self.fetched_at = _get_str(doc, "fetched_at")
        raw_providers = _as_dict(doc.get("providers")) or {}
        self.by_provider: dict[str, dict[str, tuple[str, dict[str, object]]]] = {}
        for provider_key, raw_models in raw_providers.items():
            models_map = _as_dict(raw_models)
            if not models_map:
                continue
            indexed: dict[str, tuple[str, dict[str, object]]] = {}
            for model_key, raw_entry in models_map.items():
                entry_obj = _as_dict(raw_entry)
                if entry_obj is not None:
                    indexed[model_key.lower()] = (model_key, entry_obj)
            if indexed:
                self.by_provider[provider_key] = indexed

    @property
    def stale(self) -> bool:
        return _is_stale(self.fetched_at)

    def _find_in_provider(
        self, provider_key: str, candidate_ids: list[str]
    ) -> tuple[str, dict[str, object]] | None:
        indexed = self.by_provider.get(provider_key)
        if not indexed:
            return None
        for cid in candidate_ids:
            found = indexed.get(cid.lower())
            if found is not None:
                return found
        return None

    def lookup(self, provider_kind: str, model_id: str) -> ModelsDevEntry | None:
        cleaned = model_id.strip()
        if not cleaned:
            return None
        candidate_ids = [cleaned]
        stripped = _strip_prefix(cleaned)
        if stripped != cleaned:
            candidate_ids.append(stripped)

        preferred = _KIND_TO_CATALOG_PROVIDERS.get(provider_kind.strip().lower(), ())
        for provider_key in preferred:
            found = self._find_in_provider(provider_key, candidate_ids)
            if found is not None:
                matched_id, obj = found
                return _decode_entry(matched_id, obj, match_scope="provider")

        # Cross-provider fallback: never infer protocol, only accept unambiguous metadata.
        matches: list[ModelsDevEntry] = []
        for provider_key in self.by_provider:
            if provider_key in preferred:
                continue
            found = self._find_in_provider(provider_key, candidate_ids)
            if found is not None:
                matched_id, obj = found
                matches.append(_decode_entry(matched_id, obj, match_scope="cross_provider"))
        if not matches:
            return None
        contexts = {m.context_length for m in matches if m.context_length is not None}
        names = {m.display_name for m in matches if m.display_name}
        modalities = {m.input_modalities for m in matches if m.input_modalities}
        ctx = next(iter(contexts)) if len(contexts) == 1 else None
        name = next(iter(names)) if len(names) == 1 else ""
        mods = next(iter(modalities)) if len(modalities) == 1 else ()
        if ctx is None and not name and not mods:
            return None
        return ModelsDevEntry(
            model_id=cleaned,
            display_name=name,
            context_length=ctx,
            input_modalities=mods,
            protocol=None,
            match_scope="cross_provider",
        )


def patch_from_entry(entry: ModelsDevEntry, *, allow_protocol: bool) -> MetadataPatch:
    payload: dict[str, object] = {}
    if entry.display_name:
        payload["display_name"] = entry.display_name
    if entry.context_length is not None:
        payload["context_length"] = entry.context_length
    if entry.input_modalities:
        payload["input_modalities"] = entry.input_modalities
    if allow_protocol and entry.protocol is not None:
        payload["protocol"] = entry.protocol
    return MetadataPatch.model_validate(payload)


class ModelsDevCache:
    """Manage a local JSON cache of models.dev metadata inside data_dir."""

    def __init__(self, data_dir: Path, client: httpx.AsyncClient) -> None:
        self.path = data_dir / "models-dev-cache.json"
        self.client = client
        self._snapshot: ModelsDevSnapshot | None = None

    def load(self) -> ModelsDevSnapshot | None:
        if self._snapshot is not None:
            return self._snapshot
        if not self.path.is_file():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except OSError, json.JSONDecodeError:
            return None
        doc = _as_dict(raw)
        if doc is None or doc.get("schema_version") != CACHE_SCHEMA_VERSION:
            return None
        self._snapshot = ModelsDevSnapshot(doc)
        return self._snapshot

    async def refresh(self) -> ModelsDevSnapshot:
        response = await self.client.get(MODELS_DEV_API_URL, timeout=_FETCH_TIMEOUT)
        response.raise_for_status()
        if len(response.content) > _MAX_CATALOG_BYTES:
            raise ValueError("models.dev response exceeded size limit")
        raw = json.loads(response.content.decode("utf-8"))
        raw_obj = _as_dict(raw)
        if raw_obj is None:
            raise ValueError("models.dev payload is not a JSON object")
        fetched_at = datetime.now(UTC).isoformat()
        compact = compact_models_dev_payload(raw_obj, fetched_at=fetched_at)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = self.path.with_suffix(".json.tmp")
        temp_path.write_text(
            json.dumps(compact, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        os.replace(temp_path, self.path)
        snapshot = ModelsDevSnapshot(compact)
        self._snapshot = snapshot
        return snapshot

    async def ensure_fresh(self) -> ModelsDevSnapshot | None:
        """Return a fresh snapshot, refreshing best-effort when missing or stale."""
        current = self.load()
        if current is not None and not _is_stale(current.fetched_at):
            return current
        try:
            return await self.refresh()
        except Exception:
            return current
