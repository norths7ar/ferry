"""Upstream model discovery across supported provider protocols."""

from dataclasses import dataclass

from pydantic import JsonValue, TypeAdapter, ValidationError

from backend.storage import ProviderRecord

from .http import OutboundHTTP, ProviderRequestError
from .registry import CatalogFormat, catalog_format, discovery_url
from .selection import supported

_JSON_OBJECT = TypeAdapter(dict[str, JsonValue])


@dataclass(frozen=True, slots=True)
class DiscoveredModel:
    native_model_id: str
    display_name: str | None = None
    context_length: int | None = None
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    supports_reasoning: bool | None = None
    codex_context_window: int | None = None
    codex_max_context_window: int | None = None
    input_modalities: tuple[str, ...] | None = None
    reasoning_levels: tuple[str, ...] | None = None
    visible: bool | None = None
    priority: int | None = None


def _text(value: JsonValue | None) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _integer(value: JsonValue | None) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _tokens(value: JsonValue | None) -> int | None:
    number = _integer(value)
    return number if number and number > 0 else None


def _strings(value: JsonValue | None) -> tuple[str, ...] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        return None
    return tuple(item for item in value if isinstance(item, str))


def _row_model(row: dict[str, JsonValue], format_: CatalogFormat) -> DiscoveredModel | None:
    if format_ == "chatgpt":
        if row.get("supported_in_api") is False or row.get("visibility") == "hide":
            return None
        model_id = _text(row.get("slug"))
    elif format_ == "google":
        methods = _strings(row.get("supportedGenerationMethods"))
        if methods is None or "generateContent" not in methods:
            return None
        model_id = _text(row.get("name"))
        if model_id:
            model_id = model_id.removeprefix("models/")
    else:
        model_id = _text(row.get("id"))
    if not model_id:
        raise ProviderRequestError("Upstream model entry has no valid model identifier")
    levels = _strings(row.get("reasoning_levels"))
    if format_ == "chatgpt":
        efforts = row.get("supported_reasoning_levels")
        if isinstance(efforts, list):
            levels = tuple(
                effort
                for item in efforts
                if isinstance(item, dict)
                if (effort := _text(item.get("effort"))) is not None
            )
    context = _tokens(row.get("context_length"))
    window = _tokens(row.get("context_window"))
    max_window = _tokens(row.get("max_context_window"))
    max_input = _tokens(row.get("max_input_tokens"))
    max_output = _tokens(row.get("max_output_tokens"))
    reasoning = row.get("supports_reasoning")
    if not isinstance(reasoning, bool):
        reasoning = True if levels else None
    if format_ == "google":
        max_input = _tokens(row.get("inputTokenLimit")) or max_input
        max_output = _tokens(row.get("outputTokenLimit")) or max_output
        context = context or max_input
    elif format_ != "chatgpt":
        context = context or max_window or window
    visible = row.get("visible")
    display_name = _text(row.get("display_name")) or _text(row.get("displayName"))
    if format_ != "google":
        display_name = display_name or _text(row.get("name"))
    return DiscoveredModel(
        native_model_id=model_id,
        display_name=display_name,
        context_length=context,
        max_input_tokens=max_input,
        max_output_tokens=max_output,
        supports_reasoning=reasoning,
        codex_context_window=window if format_ == "chatgpt" else None,
        codex_max_context_window=max_window if format_ == "chatgpt" else None,
        input_modalities=_strings(row.get("input_modalities")),
        reasoning_levels=levels,
        visible=visible if isinstance(visible, bool) else None,
        priority=_integer(row.get("priority")),
    )


class ModelDiscovery:
    def __init__(self, outbound: OutboundHTTP, *, client_version: str = "0.159.0") -> None:
        self.outbound = outbound
        self.client_version = client_version

    async def discover(self, provider: ProviderRecord) -> list[DiscoveredModel]:
        address = discovery_url(provider)
        format_ = catalog_format(provider)
        params = {"client_version": self.client_version} if format_ == "chatgpt" else {}
        models: dict[str, DiscoveredModel] = {}
        cursors: set[str] = set()
        while True:
            response = await self.outbound.request(
                provider, "GET", address, params=params, discovery=True
            )
            if response.status_code != 200:
                raise ProviderRequestError(
                    f"Model discovery failed with HTTP {response.status_code}"
                )
            try:
                payload = _JSON_OBJECT.validate_json(response.content)
            except ValidationError:
                raise ProviderRequestError("Upstream did not return a model list") from None
            data = payload.get("models" if format_ in {"chatgpt", "google"} else "data")
            if payload.get("error") or not isinstance(data, list):
                raise ProviderRequestError("Upstream did not return a model list")
            for row in data:
                if not isinstance(row, dict):
                    raise ProviderRequestError("Upstream model entry is not an object")
                model = _row_model(row, format_)
                if model is not None and supported(provider.kind, model.native_model_id, row):
                    models[model.native_model_id] = model
            if format_ == "google":
                token = payload.get("nextPageToken")
                if token is None or token == "":
                    return list(models.values())
                cursor = _text(token)
                if cursor is None:
                    raise ProviderRequestError("Upstream model pagination token is invalid")
                parameter = "pageToken"
            elif payload.get("has_more"):
                if format_ != "anthropic":
                    raise ProviderRequestError("Upstream model pagination is unsupported")
                cursor = _text(payload.get("last_id"))
                if not cursor or not data:
                    raise ProviderRequestError("Upstream model pagination did not advance")
                parameter = "after_id"
            else:
                return list(models.values())
            if cursor in cursors:
                raise ProviderRequestError("Upstream model pagination did not advance")
            cursors.add(cursor)
            params[parameter] = cursor
