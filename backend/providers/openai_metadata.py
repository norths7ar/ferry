"""Verified Responses API capabilities and Codex-specific catalog hints."""

from pathlib import Path

import httpx
from pydantic import BaseModel, Field, PositiveInt

from backend.metadata_cache import MetadataCache
from backend.storage import MetadataPatch

CODEX_CATALOG_VERSION = "rust-v0.177.4"
CODEX_CATALOG_URL = (
    f"https://raw.githubusercontent.com/openai/codex/{CODEX_CATALOG_VERSION}/"
    "codex-rs/models-manager/models.json"
)

# https://developers.openai.com/api/docs/guides/deployment-checklist
# Fixed Responses efforts only. Persistent reasoning is a separate mode.
_FIXED = ("low", "medium", "high", "xhigh", "max")
_RESPONSES_LEVELS = {
    "gpt-6.3-astra": _FIXED,
    "gpt-6.2-astra": _FIXED,
    "gpt-6.2-sol": _FIXED,
    "gpt-6.1-terra": ("none", *_FIXED),
    "gpt-6-luna": ("none", *_FIXED),
}


def openai_patch(model_id: str) -> MetadataPatch:
    levels = _RESPONSES_LEVELS.get(model_id)
    if not levels:
        return MetadataPatch()
    return MetadataPatch(reasoning_levels=levels, supports_reasoning=True)


class _Level(BaseModel):
    effort: str


class _Model(BaseModel):
    slug: str = Field(min_length=1)
    context_window: PositiveInt | None = None
    max_context_window: PositiveInt | None = None
    supported_reasoning_levels: list[_Level] = Field(default_factory=list)

    def patch(self, *, subscription: bool) -> MetadataPatch:
        fields: dict[str, object] = {}
        if self.context_window is not None:
            fields["codex_context_window"] = self.context_window
        if self.max_context_window is not None:
            fields["codex_max_context_window"] = self.max_context_window
        levels = [
            level.effort
            for level in self.supported_reasoning_levels
            if level.effort in ("none", "minimal", *_FIXED)
        ]
        # Codex selector choices don't describe public Responses API support.
        if subscription and levels:
            fields["reasoning_levels"] = levels
            fields["supports_reasoning"] = True
        return MetadataPatch.model_validate(fields)


class _Snapshot(BaseModel):
    source: str
    fetched_at: str
    models: list[_Model] = Field(min_length=1)


class CodexCatalogCache(MetadataCache[_Snapshot]):
    """Fetch once per pinned release and keep the prior release if an update fails."""

    def __init__(self, data_dir: Path, client: httpx.AsyncClient) -> None:
        super().__init__(data_dir / "codex-catalog-cache.json", client, CODEX_CATALOG_URL)

    def _compact(self, payload: dict[str, object], fetched_at: str) -> dict[str, object]:
        # Discard instructions, tool definitions and all other unrelated client configuration.
        return _Snapshot.model_validate(
            {"source": self.url, "fetched_at": fetched_at, "models": payload.get("models")},
            strict=True,
        ).model_dump()

    def _decode(self, doc: dict[str, object]) -> _Snapshot:
        return _Snapshot.model_validate(doc, strict=True)

    async def ensure_fresh(self, *, subscription: bool) -> dict[str, MetadataPatch] | None:
        snapshot = await self._ensure(lambda current: current.source != self.url)
        if snapshot is None:
            return None
        return {model.slug: model.patch(subscription=subscription) for model in snapshot.models}
