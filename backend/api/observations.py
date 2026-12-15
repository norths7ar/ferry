"""Filtered observations, aggregate reported usage, and a local runtime overview."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import AwareDatetime, Field, model_validator

from backend.config import RuntimeConfig

from .chatgpt import ChatGPTStatus, get_status
from .common import ERROR_RESPONSES, APIModel, ManagementRoute, get_storage

router = APIRouter(tags=["Observations"], route_class=ManagementRoute, responses=ERROR_RESPONSES)


class RequestFilter(APIModel):
    provider_id: str | None = None
    model_id: str | None = None
    status: str | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None

    @model_validator(mode="after")
    def ordered(self) -> RequestFilter:
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError("Start must be before end")
        return self

    def filters(self) -> dict[str, str | None]:
        return {
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "status": self.status,
            "start": self.start.astimezone(UTC).isoformat() if self.start else None,
            "end": self.end.astimezone(UTC).isoformat() if self.end else None,
        }


class RequestQuery(RequestFilter):
    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class RequestView(APIModel):
    id: str
    started_at: AwareDatetime
    provider_id: str
    model_id: str
    status: str
    duration_ms: float
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cached_input_tokens: int | None
    error_code: str | None


class RequestPage(APIModel):
    items: list[RequestView]
    total: int
    limit: int
    offset: int


class RequestSummary(APIModel):
    total_requests: int
    error_count: int
    status_counts: dict[str, int]
    input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cached_input_tokens: int | None


class RequestBucket(APIModel):
    start: AwareDatetime
    count: int


class Overview(APIModel):
    ready: bool
    shutting_down: bool
    host: str
    port: int
    provider_count: int
    model_count: int
    chatgpt: ChatGPTStatus
    recent_since: AwareDatetime
    recent_summary: RequestSummary
    recent_requests: list[RequestView]


@router.get("/requests", response_model=RequestPage, status_code=200)
async def list_requests(request: Request, query: Annotated[RequestQuery, Query()]) -> RequestPage:
    page = get_storage(request).requests.query(
        **query.filters(), limit=query.limit, offset=query.offset
    )
    return RequestPage.model_validate(page)


@router.get("/requests/summary", response_model=RequestSummary, status_code=200)
async def summarize_requests(
    request: Request, query: Annotated[RequestFilter, Query()]
) -> RequestSummary:
    return RequestSummary.model_validate(get_storage(request).requests.aggregate(**query.filters()))


@router.get("/requests/trend", response_model=list[RequestBucket], status_code=200)
async def request_trend(
    request: Request, query: Annotated[RequestFilter, Query()]
) -> list[RequestBucket]:
    return [
        RequestBucket(start=start, count=count)
        for start, count in get_storage(request).requests.trend(**query.filters())
    ]


@router.get("/overview", response_model=Overview, status_code=200)
async def overview(request: Request) -> Overview:
    storage = get_storage(request)
    config: RuntimeConfig = request.app.state.config
    since = datetime.now(UTC) - timedelta(hours=24)
    return Overview(
        ready=bool(request.app.state.ready),
        shutting_down=bool(request.app.state.shutting_down),
        host=config.host,
        port=config.port,
        provider_count=len(storage.providers.list()),
        model_count=len(storage.models.list()),
        chatgpt=await get_status(request),
        recent_since=since,
        recent_summary=RequestSummary.model_validate(
            storage.requests.aggregate(start=since.isoformat())
        ),
        recent_requests=[
            RequestView.model_validate(item)
            for item in storage.requests.query(start=since.isoformat(), limit=10).items
        ],
    )
