"""Model directory management over the existing provenance-aware repository."""

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field

from backend.providers.registry import Protocol
from backend.providers.selection import recommended
from backend.storage import FieldSource, MetadataPatch, ModelRecord, Storage

from .common import ERROR_RESPONSES, APIError, APIModel, ManagementRoute, get_storage

type MetadataField = Literal[
    "display_name",
    "context_length",
    "max_input_tokens",
    "max_output_tokens",
    "supports_reasoning",
    "codex_context_window",
    "codex_max_context_window",
    "input_modalities",
    "reasoning_levels",
    "visible",
    "priority",
    "protocol",
]
type NonemptyString = Annotated[str, Field(min_length=1)]
type PositiveTokens = Annotated[int, Field(gt=0)]


class MetadataInput(MetadataPatch):
    display_name: Annotated[str, Field(min_length=1)] | None = None
    context_length: PositiveTokens | None = None
    max_input_tokens: PositiveTokens | None = None
    max_output_tokens: PositiveTokens | None = None
    codex_context_window: PositiveTokens | None = None
    codex_max_context_window: PositiveTokens | None = None
    input_modalities: tuple[NonemptyString, ...] = ("text",)
    reasoning_levels: tuple[NonemptyString, ...] = ()
    protocol: Protocol | None = None


class SourceView(APIModel):
    manual: MetadataPatch
    discovered: MetadataPatch
    openai: MetadataPatch
    models_dev: MetadataPatch
    codex: MetadataPatch
    static: MetadataPatch
    listed: bool | None


class ModelView(APIModel):
    public_id: str
    route_id: str
    provider_id: str
    native_model_id: str
    display_name: str
    context_length: int | None
    max_input_tokens: int | None
    max_output_tokens: int | None
    supports_reasoning: bool | None
    codex_context_window: int | None
    codex_max_context_window: int | None
    input_modalities: tuple[str, ...]
    reasoning_levels: tuple[str, ...]
    visible: bool
    priority: int
    protocol: Protocol | None = None
    sources: SourceView
    field_sources: dict[MetadataField, FieldSource]


class StaticModelInput(APIModel):
    provider_id: NonemptyString
    native_model_id: NonemptyString
    metadata: MetadataInput = Field(default_factory=MetadataInput)


class ManualMetadataInput(APIModel):
    route_id: NonemptyString
    metadata: MetadataInput


class VisibilityInput(APIModel):
    provider_id: NonemptyString
    action: Literal["show", "hide", "recommend"]
    route_ids: list[NonemptyString]


class ClearOverridesInput(APIModel):
    route_id: NonemptyString
    source: Literal["manual", "static"] = "manual"
    fields: list[MetadataField] | None = None


def model_view(storage: Storage, record: ModelRecord) -> ModelView:
    sources = storage.models.sources(record.route_id)
    resolved, field_sources = sources.resolve(record)
    values = asdict(resolved)
    values.pop("provider_slug")
    return ModelView.model_validate(
        values
        | {
            "public_id": resolved.public_id,
            "sources": SourceView.model_validate(sources),
            "field_sources": field_sources,
        }
    )


def require_model(storage: Storage, route_id: str) -> ModelRecord:
    record = storage.models.get(route_id)
    if record is None:
        raise APIError(404, "model_not_found", "Model route does not exist.")
    return record


router = APIRouter(
    prefix="/models", tags=["Models"], route_class=ManagementRoute, responses=ERROR_RESPONSES
)


@router.get("", response_model=list[ModelView], response_model_exclude_unset=True, status_code=200)
async def list_models(request: Request, provider_id: str | None = None) -> list[ModelView]:
    storage = get_storage(request)
    if provider_id is not None and storage.providers.get(provider_id) is None:
        raise APIError(404, "provider_not_found", "Provider does not exist.")
    return [model_view(storage, record) for record in storage.models.list(provider_id)]


@router.post("/visibility", response_model=list[ModelView], response_model_exclude_unset=True)
async def set_model_visibility(request: Request, body: VisibilityInput) -> list[ModelView]:
    storage = get_storage(request)
    provider = storage.providers.get(body.provider_id)
    if provider is None:
        raise APIError(404, "provider_not_found", "Provider does not exist.")
    models = storage.models.list(provider.id)
    if body.action == "recommend":
        if provider.kind != "openai" or body.route_ids:
            raise APIError(
                400, "invalid_selection", "Recommendations apply to an entire OpenAI connection."
            )
        listed = [
            model for model in models if storage.models.sources(model.route_id).listed is True
        ]
        defaults = recommended(provider.kind, {model.native_model_id for model in listed})
        changes = {model.route_id: model.native_model_id in defaults for model in listed}
    else:
        if not body.route_ids or set(body.route_ids) - {model.route_id for model in models}:
            raise APIError(400, "invalid_selection", "Select models from this provider.")
        changes = dict.fromkeys(body.route_ids, body.action == "show")
    storage.models.set_visibility(provider.id, changes)
    return await list_models(request, provider.id)


@router.post(
    "/static", response_model=list[ModelView], response_model_exclude_unset=True, status_code=200
)
async def add_static_model(request: Request, body: StaticModelInput) -> list[ModelView]:
    storage = get_storage(request)
    if storage.providers.get(body.provider_id) is None:
        raise APIError(404, "provider_not_found", "Provider does not exist.")
    records = storage.models.add_static(body.provider_id, body.native_model_id, body.metadata)
    return [model_view(storage, record) for record in records]


@router.patch(
    "/manual", response_model=ModelView, response_model_exclude_unset=True, status_code=200
)
async def set_manual_metadata(request: Request, body: ManualMetadataInput) -> ModelView:
    storage = get_storage(request)
    require_model(storage, body.route_id)
    return model_view(storage, storage.models.set_manual(body.route_id, body.metadata))


@router.post(
    "/clear-overrides", response_model=ModelView, response_model_exclude_unset=True, status_code=200
)
async def clear_model_overrides(request: Request, body: ClearOverridesInput) -> ModelView:
    storage = get_storage(request)
    require_model(storage, body.route_id)
    record = storage.models.clear_overrides(body.route_id, source=body.source, fields=body.fields)
    return model_view(storage, record)


@router.delete("", status_code=204, response_class=Response)
async def delete_model(request: Request, route_id: Annotated[str, Query(min_length=1)]) -> Response:
    storage = get_storage(request)
    require_model(storage, route_id)
    storage.models.delete(route_id)
    return Response(status_code=204)
