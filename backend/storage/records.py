"""Internal persistence records; credentials are deliberately separate."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProviderRecord:
    """Connection metadata only; adapters must keep secret URL parameters in credentials."""

    id: str
    name: str
    kind: str
    protocol: str
    base_url: str


@dataclass(frozen=True, slots=True)
class ModelRecord:
    route_id: str
    provider_id: str
    native_model_id: str
    display_name: str
    context_length: int | None = None
    input_modalities: tuple[str, ...] = ("text",)
    reasoning_levels: tuple[str, ...] = ()
    visible: bool = True
    priority: int = 0
    protocol: str | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    supports_reasoning: bool | None = None
    codex_context_window: int | None = None
    codex_max_context_window: int | None = None


@dataclass(frozen=True, slots=True)
class HarnessRecord:
    id: str
    client: str
    config_path: str
    has_snapshot: bool
    applied_at: str


@dataclass(frozen=True, slots=True)
class RequestRecord:
    id: str
    started_at: str
    provider_id: str
    model_id: str
    status: str
    duration_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cached_input_tokens: int | None = None
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class RequestPage:
    items: list[RequestRecord]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class RequestSummary:
    total_requests: int
    error_count: int
    status_counts: dict[str, int]
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cached_input_tokens: int | None
