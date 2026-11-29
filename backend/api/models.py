"""Model directory management over the existing provenance-aware repository."""

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field

from backend.providers.registry import Protocol
from backend.storage import MetadataPatch, ModelRecord, Storage

from .common import ERROR_RESPONSES, APIError, APIModel, ManagementRoute, get_storage

type MetadataField = Literal[
    "display_name",
    "context_length",
    "input_modalities",
    "reasoning_levels",
    "visible",
    "priority",
    "protocol",
]
type NonemptyString = Annotated[str, Field(min_length=1)]


class MetadataInput(MetadataPatch):
    display_name: Annotated[str, Field(min_length=1)] | None = None
    context_length: Annotated[int, Field(gt=0)] | None = None
    input_modalities: tuple[NonemptyString, ...] = ("text",)
    reasoning_levels: tuple[NonemptyString, ...] = ()
    protocol: Protocol | None = None


class SourceView(APIModel):
    manual: MetadataPatch
    discovered: MetadataPatch
    static: MetadataPatch
    listed: bool | None


class ModelView(APIModel):
    route_id: str
    provider_id: str
    native_model_id: str
    display_name: str
    context_length: int | None
    input_modalities: tuple[str, ...]
    reasoning_levels: tuple[str, ...]
    visible: bool
    priority: int
    protocol: Protocol | None = None
    sources: SourceView


class StaticModelInput(APIModel):
    provider_id: NonemptyString
    native_model_id: NonemptyString
    metadata: MetadataInput = Field(default_factory=MetadataInput)


class ManualMetadataInput(APIModel):
    route_id: NonemptyString
    metadata: MetadataInput


class ClearOverridesInput(APIModel):
    route_id: NonemptyString
    source: Literal["manual", "static"] = "manual"
    fields: list[MetadataField] | None = None


def model_view(storage: Storage, record: ModelRecord) -> ModelView:
    sources = storage.models.sources(record.route_id)
    return ModelView.model_validate(
        asdict(record)
        | {
            "sources": SourceView(
                manual=sources.manual,
                discovered=sources.discovered,
                static=sources.static,
                listed=sources.listed,
            )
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
