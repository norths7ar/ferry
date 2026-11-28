"""FastAPI application entry point for Ferry."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from backend.config import RuntimeConfig, load_runtime_config
from backend.storage import Storage

SERVICE_ID = "ferry"
HEALTH_SCHEMA_VERSION = 1


def create_app(config: RuntimeConfig | None = None) -> FastAPI:
    runtime_config = config or load_runtime_config()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.ready = False
        application.state.shutting_down = False
        storage = Storage.open(runtime_config.data_dir)
        application.state.storage = storage
        application.state.ready = True
        try:
            yield
        finally:
            application.state.shutting_down = True
            application.state.ready = False
            storage.close()
            application.state.storage = None

    application = FastAPI(
        title="Ferry",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.config = runtime_config
    application.state.ready = False
    application.state.shutting_down = False
    application.state.storage = None

    @application.get("/health")
    async def health() -> JSONResponse:
        is_ok = bool(application.state.ready) and not bool(application.state.shutting_down)
        detail = (
            "运行中" if is_ok else "正在停止" if application.state.shutting_down else "尚未就绪"
        )
        payload = {
            "schema_version": HEALTH_SCHEMA_VERSION,
            "ok": is_ok,
            "service": SERVICE_ID,
            "pid": os.getpid(),
            "port": runtime_config.port,
            "detail": detail,
        }
        return JSONResponse(
            content=payload,
            status_code=200 if is_ok else 503,
            headers={"Cache-Control": "no-store"},
        )

    return application


app = create_app()
