"""Provider destinations adapted from OpenCodex (MIT; THIRD_PARTY_NOTICES.md)."""

from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from backend.storage import ProviderRecord

type Protocol = Literal["openai-chat", "openai-responses", "anthropic", "google-genai"]
type CatalogFormat = Literal["openai", "anthropic", "chatgpt", "google"]

PROTOCOLS: tuple[Protocol, ...] = ("openai-chat", "openai-responses", "anthropic", "google-genai")


@dataclass(frozen=True, slots=True)
class Destination:
    id: str
    base_url: str
    protocol: Protocol
    discovery_url: str | None = None


@dataclass(frozen=True, slots=True)
class Preset:
    id: str
    name: str
    destinations: tuple[Destination, ...]
    authentication: Literal["api-key", "oauth", "optional-key"] = "api-key"


PRESETS: tuple[Preset, ...] = (
    Preset(
        "openai",
        "OpenAI API",
        (
            Destination("api", "https://api.openai.com/v1", "openai-responses"),
            Destination(
                "api-root",
                "https://api.openai.com",
                "openai-responses",
                "https://api.openai.com/v1/models",
            ),
        ),
    ),
    Preset(
        "chatgpt",
        "ChatGPT",
        (Destination("codex", "https://chatgpt.com/backend-api/codex", "openai-responses"),),
        "oauth",
    ),
    Preset(
        "deepseek",
        "DeepSeek API",
        (
            Destination(
                "api", "https://api.deepseek.com", "openai-chat", "https://api.deepseek.com/models"
            ),
            Destination(
                "api-v1",
                "https://api.deepseek.com/v1",
                "openai-chat",
                "https://api.deepseek.com/models",
            ),
            Destination(
                "anthropic",
                "https://api.deepseek.com/anthropic",
                "anthropic",
                "https://api.deepseek.com/models",
            ),
        ),
    ),
    Preset(
        "mimo",
        "MiMo API",
        (
            Destination(
                "api",
                "https://api.xiaomimimo.com/v1",
                "openai-chat",
                "https://api.xiaomimimo.com/v1/models",
            ),
            Destination(
                "anthropic",
                "https://api.xiaomimimo.com/anthropic",
                "anthropic",
                "https://api.xiaomimimo.com/v1/models",
            ),
            Destination(
                "token-plan",
                "https://token-plan-cn.xiaomimimo.com/v1",
                "openai-chat",
                "https://token-plan-cn.xiaomimimo.com/v1/models",
            ),
            Destination(
                "token-plan-anthropic",
                "https://token-plan-cn.xiaomimimo.com/anthropic",
                "anthropic",
                "https://token-plan-cn.xiaomimimo.com/v1/models",
            ),
        ),
    ),
    Preset(
        "opencode-zen",
        "OpenCode Zen",
        (Destination("zen", "https://opencode.ai/zen/v1", "openai-chat"),),
    ),
    Preset(
        "opencode-go",
        "OpenCode Go",
        (
            Destination("go", "https://opencode.ai/zen/go/v1", "openai-chat"),
            Destination("inference", "https://opencode.ai/inference/go/v1", "openai-chat"),
        ),
    ),
    Preset(
        "google-ai-studio",
        "Google AI Studio API",
        (Destination("api", "https://generativelanguage.googleapis.com/v1beta", "google-genai"),),
    ),
    Preset("custom", "自定义兼容端点", (), "optional-key"),
)


def validate_base_url(value: str) -> None:
    """Permit normal OS networking, including loopback, LAN and Clash Fake-IP."""
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
        _ = parsed.port
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Provider URL must use HTTP(S) with a host and no embedded credentials")


def preset(kind: str) -> Preset:
    for item in PRESETS:
        if item.id == kind:
            return item
    raise ValueError("Unknown provider preset")


def _address_key(value: str) -> tuple[str, str | None, int, str]:
    parsed = urlsplit(value)
    return (
        parsed.scheme,
        parsed.hostname,
        parsed.port or (443 if parsed.scheme == "https" else 80),
        parsed.path.rstrip("/"),
    )


def matched_destination(provider: ProviderRecord) -> Destination | None:
    for destination in preset(provider.kind).destinations:
        if _address_key(provider.base_url) == _address_key(destination.base_url):
            return destination
    return None


def validate_provider(provider: ProviderRecord) -> None:
    validate_base_url(provider.base_url)
    preset(provider.kind)
    if provider.protocol not in PROTOCOLS:
        raise ValueError("Unknown provider protocol")
    if provider.kind == "chatgpt" and (
        provider.protocol != "openai-responses"
        or matched_destination(provider) is None
        or urlsplit(provider.base_url).query
        or urlsplit(provider.base_url).fragment
    ):
        raise ValueError("ChatGPT OAuth requires the fixed subscription Responses destination")
    if provider.kind == "google-ai-studio" and provider.protocol != "google-genai":
        raise ValueError("Google AI Studio uses the native Google GenAI protocol")


def create_provider(
    provider_id: str,
    kind: str,
    *,
    name: str | None = None,
    destination_id: str | None = None,
    base_url: str | None = None,
    protocol: Protocol | None = None,
) -> ProviderRecord:
    definition = preset(kind)
    destination = next(
        (
            item
            for item in definition.destinations
            if destination_id is None or item.id == destination_id
        ),
        None,
    )
    if destination_id is not None and destination is None:
        raise ValueError("Unknown provider destination")
    if destination is None and (base_url is None or protocol is None):
        raise ValueError("Custom providers require a base URL and protocol")
    record = ProviderRecord(
        provider_id,
        name or definition.name,
        kind,
        protocol or (destination.protocol if destination else "openai-chat"),
        base_url or (destination.base_url if destination else ""),
    )
    validate_provider(record)
    return record


def discovery_url(provider: ProviderRecord) -> str:
    validate_provider(provider)
    parsed = urlsplit(provider.base_url)
    destination = matched_destination(provider)
    if destination and destination.discovery_url:
        resolved = urlsplit(destination.discovery_url)
        return resolved._replace(query=parsed.query).geturl()
    path = parsed.path.rstrip("/")
    if provider.protocol == "anthropic" and not path:
        path = "/v1"
    return parsed._replace(path=path + "/models", fragment="").geturl()


def catalog_format(provider: ProviderRecord) -> CatalogFormat:
    if provider.kind == "chatgpt":
        return "chatgpt"
    if provider.kind in {"deepseek", "mimo"}:
        return "openai"
    if provider.protocol == "google-genai":
        return "google"
    return "anthropic" if provider.protocol == "anthropic" else "openai"
