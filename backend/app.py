"""FastAPI application entry point for Ferry."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.api import build_management_router
from backend.api.common import error_response
from backend.auth import ChatGPTAuth
from backend.catalog import ModelCatalog
from backend.config import RuntimeConfig, load_runtime_config
from backend.frontend import mount_frontend
from backend.gateway import Gateway, build_router
from backend.models_dev import ModelsDevCache
from backend.providers import ModelDiscovery, OutboundHTTP
from backend.providers.openai_metadata import CodexCatalogCache
from backend.storage import Storage

SERVICE_ID = "ferry"
HEALTH_SCHEMA_VERSION = 1


def create_app(config: RuntimeConfig | None = None) -> FastAPI:
    runtime_config = config or load_runtime_config()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.ready = False
        application.state.shutting_down = False
        try:
            async with AsyncExitStack() as resources:
                storage = Storage.open(runtime_config.data_dir)
                resources.callback(storage.close)
                application.state.storage = storage
                client = await resources.enter_async_context(
                    httpx.AsyncClient(timeout=30, follow_redirects=False, trust_env=True)
                )
                application.state.http = client
                chatgpt = ChatGPTAuth(storage, client)
                resources.push_async_callback(chatgpt.close)
                application.state.chatgpt = chatgpt
                outbound = OutboundHTTP(client, storage, chatgpt)
                application.state.outbound = outbound
                discovery = ModelDiscovery(outbound)
                models_dev = ModelsDevCache(runtime_config.data_dir, client)
                codex_catalog = CodexCatalogCache(runtime_config.data_dir, client)
                application.state.catalog = ModelCatalog(
                    storage, discovery, models_dev, codex_catalog
                )
                gateway = Gateway(storage, outbound)
                resources.callback(gateway.close)
                application.state.gateway = gateway
                application.state.ready = True
                try:
                    yield
                finally:
                    application.state.shutting_down = True
                    application.state.ready = False
        finally:
            application.state.shutting_down = True
            application.state.ready = False
            application.state.storage = None
            application.state.http = None
            application.state.chatgpt = None
            application.state.outbound = None
            application.state.catalog = None
            application.state.gateway = None

    application = FastAPI(
        title="Ferry",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.config = runtime_config
    application.state.ready = False
    application.state.shutting_down = False
    application.state.storage = None
    application.state.http = None
    application.state.chatgpt = None
    application.state.outbound = None
    application.state.catalog = None
    application.state.gateway = None
    application.include_router(build_router())
    application.include_router(build_management_router())

    @application.exception_handler(HTTPException)
    async def handle_http_error(request: Request, error: HTTPException):
        if request.url.path == "/api" or request.url.path.startswith("/api/"):
            return error_response(
                error.status_code, "request_error", "Request could not be processed"
            )
        return await http_exception_handler(request, error)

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

    mount_frontend(application)
    return application


app = create_app()
