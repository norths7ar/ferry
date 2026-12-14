"""Conversation model eligibility and provider-specific catalog defaults."""

import re

from pydantic import JsonValue

_NON_CHAT_TYPES = {
    "asr",
    "audio",
    "embedding",
    "embeddings",
    "image",
    "image_generation",
    "moderation",
    "realtime",
    "speech",
    "transcription",
    "tts",
    "video",
}

# Match known product families, not arbitrary mentions of an input modality.
_NON_CHAT_ID = re.compile(
    r"(?:tts|whisper|dall-e|chatgpt-image|text-embedding|text-moderation|omni-moderation"
    r"|gpt-(?:image|live)"
    r"|gpt-(?:\d[\w.]*-)?(?:mini-)?(?:audio|realtime|transcribe|tts)"
    r"|mimo-(?:v\d+(?:\.\d+)*-)?(?:asr|tts)"
    r"|gemini-live|gemini-[\w.-]+-(?:image|tts|native-audio|live))"
    r"(?:-|$)",
    re.IGNORECASE,
)
_SNAPSHOT = re.compile(r"(.+)-\d{4}-\d{2}-\d{2}")
_SERIES = re.compile(r"gpt-(\d+(?:\.\d+)*)-(astra|sol|terra|luna)")


def supported(kind: str, model_id: str, row: dict[str, JsonValue]) -> bool:
    """Keep unknown models unless the provider or a known ID identifies a non-chat model."""
    model_type = row.get("type")
    if isinstance(model_type, str) and model_type.strip().lower() in _NON_CHAT_TYPES:
        return False
    if kind == "google-ai-studio" and model_id.startswith(("imagen-", "veo-")):
        return False
    return not _NON_CHAT_ID.match(model_id.rsplit("/", 1)[-1])


def recommended(kind: str, model_ids: set[str]) -> set[str]:
    """Select the newest general release per OpenAI series, if present."""
    if kind != "openai":
        return model_ids.copy()

    latest: dict[str, tuple[tuple[int, ...], str]] = {}
    candidates: set[str] = set()
    for model_id in model_ids:
        snapshot = _SNAPSHOT.fullmatch(model_id)
        base = snapshot[1] if snapshot else model_id
        if (snapshot and base in model_ids) or base.endswith("-healthcare"):
            continue
        candidates.add(model_id)
        if match := _SERIES.fullmatch(base):
            version = tuple(map(int, match[1].split(".")))
            series = match[2]
            if series not in latest or (version, model_id) > latest[series]:
                latest[series] = version, model_id

    return {model_id for _, model_id in latest.values()} or candidates
