"""Direct subscription setup without a prerequisite provider-creation workflow."""

from dataclasses import replace
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.auth.chatgpt import FlowState
from backend.providers import create_provider
from backend.storage import ProviderRecord, Storage

from .common import ERROR_RESPONSES, APIError, ManagementRoute, get_auth, get_storage
from .providers import ProviderSlug

router = APIRouter(
    prefix="/chatgpt", tags=["ChatGPT"], route_class=ManagementRoute, responses=ERROR_RESPONSES
)


class ChatGPTStatus(BaseModel):
    configured: bool
    provider_id: str | None = None
    logged_in: bool = False
    needs_reauth: bool = False
    account_label: str | None = None
    expires_at: float | None = None
    flow_state: FlowState = "idle"
    error: str | None = None
    credential_unavailable: bool = False


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["browser", "device"] = "browser"
    open_browser: bool = False
    slug: ProviderSlug | None = None


class LoginStarted(BaseModel):
    """One-time user instructions, not credentials or the reusable status DTO."""

    status: ChatGPTStatus
    authorization_url: str = Field(description="Browser authorization or device verification URL")
    user_code: str | None = Field(default=None, description="User-visible device verification code")
    manual_callback: bool
    browser_launch: Literal["skipped", "started", "failed"]


class CallbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    callback_url: SecretStr = Field(min_length=1, max_length=16384)


def subscription(storage: Storage) -> ProviderRecord | None:
    return next((item for item in storage.providers.list() if item.kind == "chatgpt"), None)


def subscription_status(request: Request) -> ChatGPTStatus:
    provider = subscription(get_storage(request))
    if provider is None:
        return ChatGPTStatus(configured=False)
    status = get_auth(request).status(provider.id)
    return ChatGPTStatus(
        configured=True,
        provider_id=provider.id,
        logged_in=status.logged_in,
        needs_reauth=status.needs_reauth,
        account_label=status.account_label,
        expires_at=status.expires_at,
        flow_state=status.flow_state,
        error=status.error,
        credential_unavailable=status.credential_unavailable,
    )


@router.get("", response_model=ChatGPTStatus, status_code=200)
async def get_status(request: Request) -> ChatGPTStatus:
    return subscription_status(request)


@router.post("/login", response_model=LoginStarted, status_code=202)
async def login(body: LoginRequest, request: Request) -> LoginStarted:
    storage = get_storage(request)
    provider = subscription(storage)
    if provider is None:
        provider = create_provider(uuid4().hex, "chatgpt", name="ChatGPT 订阅")
        provider = storage.providers.save(replace(provider, slug=body.slug or ""))
    try:
        prompt = await get_auth(request).start(
            provider.id, device=body.method == "device", open_browser=body.open_browser
        )
    except ValueError:
        raise APIError(
            409, "login_unavailable", "ChatGPT 登录未能启动，请重试或更换登录方式。"
        ) from None
    return LoginStarted(
        status=subscription_status(request),
        authorization_url=prompt.url,
        user_code=prompt.device_code,
        manual_callback=prompt.manual_callback,
        browser_launch=prompt.browser_launch,
    )


@router.post("/callback", response_model=ChatGPTStatus, status_code=202)
async def callback(body: CallbackRequest, request: Request) -> ChatGPTStatus:
    get_storage(request)
    try:
        get_auth(request).submit(body.callback_url.get_secret_value())
    except ValueError:
        raise APIError(
            400, "invalid_callback", "回调无效或不属于当前等待中的浏览器登录。"
        ) from None
    return subscription_status(request)


@router.post("/cancel", response_model=ChatGPTStatus, status_code=200)
async def cancel(request: Request) -> ChatGPTStatus:
    get_storage(request)
    await get_auth(request).cancel()
    return subscription_status(request)


@router.post("/logout", response_model=ChatGPTStatus, status_code=200)
async def logout(request: Request) -> ChatGPTStatus:
    storage = get_storage(request)
    provider = subscription(storage)
    if provider is not None:
        await get_auth(request).logout(provider.id)
    return subscription_status(request)
