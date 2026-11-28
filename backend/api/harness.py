"""Explicit Harness status, reviewed projections, apply and selective recovery."""

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field, model_validator

from backend.harness.codex import CodexOptions
from backend.harness.dsh import DshOptions
from backend.harness.manager import (
    HarnessManager,
    HarnessPreview,
    HarnessResult,
    HarnessStatus,
    TargetInput,
    target_path,
)

from .common import ERROR_RESPONSES, ManagementRoute, get_storage

router = APIRouter(
    prefix="/harness", tags=["Harness"], route_class=ManagementRoute, responses=ERROR_RESPONSES
)


class RestoreInput(TargetInput):
    revision: str | None = Field(
        default=None, description="Preview revision; reject changed files when supplied"
    )


class CodexApplyInput(RestoreInput):
    options: CodexOptions


class DshApplyInput(RestoreInput):
    options: DshOptions = Field(default_factory=DshOptions)


class CodexPreviewInput(TargetInput):
    operation: Literal["apply", "restore"] = "apply"
    options: CodexOptions | None = None

    @model_validator(mode="after")
    def valid_options(self) -> CodexPreviewInput:
        if (self.operation == "apply") != (self.options is not None):
            raise ValueError("Apply requires options; restore does not accept options")
        return self


class DshPreviewInput(TargetInput):
    operation: Literal["apply", "restore"] = "apply"


def manager(request: Request) -> HarnessManager:
    return HarnessManager(
        get_storage(request),
        request.app.state.config,
        gateway_ready=bool(request.app.state.ready) and not bool(request.app.state.shutting_down),
    )


@router.get("/codex", response_model=HarnessStatus, status_code=200)
async def codex_status(request: Request, target_dir: str | None = None) -> HarnessStatus:
    return manager(request).status("codex", target_path("codex", target_dir))


@router.post("/codex/preview", response_model=HarnessPreview, status_code=200)
async def codex_preview(request: Request, body: CodexPreviewInput) -> HarnessPreview:
    return manager(request).preview("codex", target_path("codex", body.target_dir), body.options)


@router.post("/codex/apply", response_model=HarnessResult, status_code=200)
async def codex_apply(request: Request, body: CodexApplyInput) -> HarnessResult:
    return manager(request).commit(
        "codex", target_path("codex", body.target_dir), body.options, body.revision
    )


@router.post("/codex/restore", response_model=HarnessResult, status_code=200)
async def codex_restore(request: Request, body: RestoreInput) -> HarnessResult:
    return manager(request).commit(
        "codex", target_path("codex", body.target_dir), None, body.revision
    )


@router.get("/dsh", response_model=HarnessStatus, status_code=200)
async def dsh_status(request: Request, target_dir: str | None = None) -> HarnessStatus:
    return manager(request).status("dsh", target_path("dsh", target_dir))


@router.post("/dsh/preview", response_model=HarnessPreview, status_code=200)
async def dsh_preview(request: Request, body: DshPreviewInput) -> HarnessPreview:
    return manager(request).preview(
        "dsh",
        target_path("dsh", body.target_dir),
        DshOptions() if body.operation == "apply" else None,
    )


@router.post("/dsh/apply", response_model=HarnessResult, status_code=200)
async def dsh_apply(request: Request, body: DshApplyInput) -> HarnessResult:
    return manager(request).commit(
        "dsh", target_path("dsh", body.target_dir), body.options, body.revision
    )


@router.post("/dsh/restore", response_model=HarnessResult, status_code=200)
async def dsh_restore(request: Request, body: RestoreInput) -> HarnessResult:
    return manager(request).commit("dsh", target_path("dsh", body.target_dir), None, body.revision)
