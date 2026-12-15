"""Public provider configuration and masked key previews, never full credentials."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from fastapi import APIRouter, Request, Response
from pydantic import Field, SecretStr, field_validator, model_validator

from backend.providers import create_provider
from backend.providers.http import API_KEY_NAME
from backend.providers.registry import (
    PRESETS,
    PROTOCOLS,
    Protocol,
    validate_base_url,
    validate_provider,
)
from backend.storage import ProviderRecord, Storage

from .common import (
    ERROR_RESPONSES,
    APIError,
    APIModel,
    ManagementRoute,
    get_auth,
    get_catalog,
    get_outbound,
    get_storage,
)
from .models import ModelView, model_view

type ProviderKind = Literal[
    "openai",
    "chatgpt",
    "deepseek",
    "mimo",
    "opencode-zen",
    "opencode-go",
    "google-ai-studio",
    "custom",
]
type NonemptyString = Annotated[str, Field(min_length=1)]
type ProviderSlug = Annotated[str, Field(max_length=64, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
type ProviderID = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9_.-]+$")]

_SECRET_QUERY_KEYS = {
    "key",
    "apikey",
    "api_key",
    "api-key",
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "secret",
    "client_secret",
    "password",
    "authorization",
    "signature",
    "sig",
    "x-goog-api-key",
    "x-api-key",
}


def _secret_query_key(key: str) -> bool:
    return key.casefold() in _SECRET_QUERY_KEYS


def public_base_url(value: str) -> str:
    """Legacy records may predate management validation; never expose URL credentials."""
    parts = urlsplit(value)
    netloc = parts.netloc.rsplit("@", 1)[-1]
    query = urlencode(
        [
            (key, val)
            for key, val in parse_qsl(parts.query, keep_blank_values=True)
            if not _secret_query_key(key)
        ]
    )
    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))


def validate_public_base_url(value: str) -> str:
    validate_base_url(value)
    parts = urlsplit(value)
    if any(_secret_query_key(key) for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
        raise ValueError("Store API credentials through the separate API key endpoint.")
    if parts.fragment:
        raise ValueError("Provider base URL must not contain a fragment.")
    return value


class ProviderCreate(APIModel):
    slug: ProviderSlug | None = None
    id: ProviderID | None = None
    kind: ProviderKind
    name: NonemptyString | None = None
    destination_id: NonemptyString | None = None
    base_url: NonemptyString | None = None
    protocol: Protocol | None = None

    @field_validator("id")
    @classmethod
    def available_id(cls, value: str | None) -> str | None:
        if value == "presets":
            raise ValueError("Provider ID is reserved for the presets endpoint.")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return validate_public_base_url(value) if value is not None else None


class ProviderUpdate(APIModel):
    slug: ProviderSlug | None = None
    name: NonemptyString | None = None
    base_url: NonemptyString | None = None
    protocol: Protocol | None = None

    @model_validator(mode="after")
    def no_null_fields(self) -> ProviderUpdate:
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Provider fields cannot be null.")
        return self

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        return validate_public_base_url(value) if value is not None else None


class ProviderView(APIModel):
    slug: str
    id: str
    name: str
    kind: ProviderKind
    protocol: Protocol
    base_url: str
    has_api_key: bool


class APIKeyInput(APIModel):
    api_key: SecretStr = Field(min_length=1, json_schema_extra={"writeOnly": True})


class APIKeyView(APIModel):
    configured: bool
    preview: str | None


class DestinationView(APIModel):
    id: str
    name: str
    protocol: Protocol
    base_url: str


class PresetView(APIModel):
    suggested_slug: str
    id: str
    name: str
    authentication: Literal["api-key", "oauth", "optional-key"]
    default_protocol: Protocol | None
    default_base_url: str | None
    protocols: tuple[Protocol, ...]
    destinations: list[DestinationView]


_DESTINATION_NAMES = {
    "api": "标准 API",
    "api-root": "源站根地址",
    "api-v1": "OpenAI 兼容 /v1",
    "codex": "ChatGPT 订阅",
    "anthropic": "Anthropic 兼容",
    "token-plan": "Token Plan · OpenAI 兼容",
    "token-plan-anthropic": "Token Plan · Anthropic 兼容",
    "zen": "Zen API",
    "go": "Go API",
    "inference": "Go Inference API",
}


def require_provider(storage: Storage, provider_id: str) -> ProviderRecord:
    record = storage.providers.get(provider_id)
    if record is None:
        raise APIError(404, "provider_not_found", "Provider does not exist.")
    return record


def provider_view(storage: Storage, record: ProviderRecord) -> ProviderView:
    return ProviderView.model_validate(
        asdict(record)
        | {
            "base_url": public_base_url(record.base_url),
            "has_api_key": storage.credentials.has(record.id, API_KEY_NAME),
        }
    )


router = APIRouter(
    prefix="/providers", tags=["Providers"], route_class=ManagementRoute, responses=ERROR_RESPONSES
)


@router.get("/presets", response_model=list[PresetView], status_code=200)
async def list_presets(request: Request) -> list[PresetView]:
    return [
        PresetView(
            id=definition.id,
            suggested_slug=get_storage(request).providers.suggested_slug(definition.id),
            name=definition.name,
            authentication=definition.authentication,
            default_protocol=definition.destinations[0].protocol
            if definition.destinations
            else None,
            default_base_url=definition.destinations[0].base_url
            if definition.destinations
            else None,
            protocols=("openai-responses",)
            if definition.id == "chatgpt"
            else ("google-genai",)
            if definition.id == "google-ai-studio"
            else PROTOCOLS,
            destinations=[
                DestinationView(
                    id=item.id,
                    name=_DESTINATION_NAMES[item.id],
                    protocol=item.protocol,
                    base_url=item.base_url,
                )
                for item in definition.destinations
            ],
        )
        for definition in PRESETS
    ]


@router.get("", response_model=list[ProviderView], status_code=200)
async def list_providers(request: Request) -> list[ProviderView]:
    storage = get_storage(request)
    return [provider_view(storage, record) for record in storage.providers.list()]


@router.post("", response_model=ProviderView, status_code=201)
async def add_provider(request: Request, body: ProviderCreate) -> ProviderView:
    storage = get_storage(request)
    provider_id = body.id or uuid4().hex
    if storage.providers.get(provider_id) is not None:
        raise APIError(409, "provider_exists", "Provider ID already exists.")
    if body.kind == "chatgpt" and any(item.kind == "chatgpt" for item in storage.providers.list()):
        raise APIError(
            409, "subscription_exists", "Ferry already has a ChatGPT subscription connection."
        )
    record = create_provider(
        provider_id,
        body.kind,
        name=body.name,
        destination_id=body.destination_id,
        base_url=body.base_url,
        protocol=body.protocol,
    )
    record = storage.providers.save(replace(record, slug=body.slug or ""))
    return provider_view(storage, record)


@router.get("/{provider_id}", response_model=ProviderView, status_code=200)
async def get_provider(request: Request, provider_id: str) -> ProviderView:
    storage = get_storage(request)
    return provider_view(storage, require_provider(storage, provider_id))


@router.patch("/{provider_id}", response_model=ProviderView, status_code=200)
async def update_provider(request: Request, provider_id: str, body: ProviderUpdate) -> ProviderView:
    storage = get_storage(request)
    previous = require_provider(storage, provider_id)
    updated = ProviderRecord(
        previous.id,
        body.name if body.name is not None else previous.name,
        previous.kind,
        body.protocol if body.protocol is not None else previous.protocol,
        body.base_url if body.base_url is not None else previous.base_url,
        body.slug or previous.slug,
    )
    validate_provider(updated)
    storage.providers.save(updated)
    return provider_view(storage, updated)


@router.delete("/{provider_id}", status_code=204, response_class=Response)
async def delete_provider(request: Request, provider_id: str) -> Response:
    storage = get_storage(request)
    record = require_provider(storage, provider_id)
    if record.kind == "chatgpt":
        await get_auth(request).logout(provider_id)
    storage.providers.delete(provider_id)
    return Response(status_code=204)


@router.get("/{provider_id}/api-key", response_model=APIKeyView, status_code=200)
async def get_api_key(request: Request, provider_id: str) -> APIKeyView:
    storage = get_storage(request)
    require_provider(storage, provider_id)
    value = storage.credentials.get(provider_id, API_KEY_NAME)
    if value is None:
        return APIKeyView(configured=False, preview=None)

    key = value.decode("utf-8")
    mask = "••••••••"
    preview = f"{key[:4]}{mask}{key[-4:]}" if len(key) >= 16 else mask
    return APIKeyView(configured=True, preview=preview)


@router.put("/{provider_id}/api-key", response_model=ProviderView, status_code=200)
async def set_api_key(request: Request, provider_id: str, body: APIKeyInput) -> ProviderView:
    storage = get_storage(request)
    record = require_provider(storage, provider_id)
    get_outbound(request).set_api_key(record, body.api_key.get_secret_value())
    return provider_view(storage, record)


@router.delete("/{provider_id}/api-key", response_model=ProviderView, status_code=200)
async def clear_api_key(request: Request, provider_id: str) -> ProviderView:
    storage = get_storage(request)
    record = require_provider(storage, provider_id)
    get_outbound(request).set_api_key(record, None)
    return provider_view(storage, record)


@router.post(
    "/{provider_id}/models/refresh",
    response_model=list[ModelView],
    response_model_exclude_unset=True,
    status_code=200,
)
async def refresh_models(request: Request, provider_id: str) -> list[ModelView]:
    storage = get_storage(request)
    require_provider(storage, provider_id)
    return [
        model_view(storage, record) for record in await get_catalog(request).refresh(provider_id)
    ]
