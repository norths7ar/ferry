"""Model discovery adapted from OpenCodex (MIT; THIRD_PARTY_NOTICES.md)."""

from dataclasses import dataclass

from pydantic import JsonValue, TypeAdapter, ValidationError

from backend.storage import ProviderRecord

from .http import OutboundHTTP, ProviderRequestError
from .registry import CatalogFormat, catalog_format, discovery_url

_JSON_OBJECT = TypeAdapter(dict[str, JsonValue])


@dataclass(frozen=True, slots=True)
class DiscoveredModel:
    native_model_id: str
    display_name: str | None = None
    context_length: int | None = None
    input_modalities: tuple[str, ...] | None = None
    reasoning_levels: tuple[str, ...] | None = None
    visible: bool | None = None
    priority: int | None = None


def _text(value: JsonValue | None) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _integer(value: JsonValue | None) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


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
    context = _integer(row.get("context_length"))
    if context is None:
        context = _integer(row.get("context_window"))
    if format_ == "google":
        context = _integer(row.get("inputTokenLimit"))
    visible = row.get("visible")
    display_name = _text(row.get("display_name")) or _text(row.get("displayName"))
    if format_ != "google":
        display_name = display_name or _text(row.get("name"))
    return DiscoveredModel(
        native_model_id=model_id,
        display_name=display_name,
        context_length=context,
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
                if model is not None:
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
