"""The three inbound conversation protocols, without management or harness APIs."""

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from backend.protocols.ir import ProtocolError
from backend.providers.registry import Protocol

from .engine import JSON_OBJECT, Gateway, ManagedStreamingResponse, error_body


async def _execute(request: Request, protocol: Protocol) -> Response:
    gateway: Gateway | None = request.app.state.gateway
    if gateway is None or not request.app.state.ready:
        return JSONResponse(
            error_body(protocol, "Ferry is not ready", "service_unavailable"), status_code=503
        )
    try:
        try:
            body = JSON_OBJECT.validate_json(await request.body())
        except ValidationError:
            raise ProtocolError(
                "Request body must be a JSON object", code="invalid_request"
            ) from None

        async def disconnected() -> None:
            while True:
                message = await request.receive()
                if message["type"] == "http.disconnect":
                    return

        execution = asyncio.create_task(gateway.execute(protocol, body, headers=request.headers))
        monitor = asyncio.create_task(disconnected())
        delivered = False
        try:
            completed, _ = await asyncio.wait(
                (execution, monitor), return_when=asyncio.FIRST_COMPLETED
            )
            if execution in completed and monitor not in completed:
                response = await execution
                monitor.cancel()
                await asyncio.gather(monitor, return_exceptions=True)
                delivered = True
                return response
            execution.cancel()
            await asyncio.gather(execution, return_exceptions=True)
            return Response(status_code=499)
        finally:
            for task in (execution, monitor):
                if not task.done():
                    task.cancel()
            if not delivered:
                await asyncio.gather(execution, monitor, return_exceptions=True)
            if (
                not delivered
                and execution.done()
                and not execution.cancelled()
                and execution.exception() is None
            ):
                response = execution.result()
                if isinstance(response, ManagedStreamingResponse):
                    await response.finalize()
    except ProtocolError as error:
        return JSONResponse(error_body(protocol, str(error), error.code), status_code=error.status)
    except ValueError:
        return JSONResponse(
            error_body(protocol, "Provider configuration or request is invalid", "invalid_request"),
            status_code=400,
        )


def build_router() -> APIRouter:
    router = APIRouter()

    @router.post("/v1/chat/completions")
    @router.post("/chat/completions", include_in_schema=False)
    async def chat(request: Request) -> Response:
        return await _execute(request, "openai-chat")

    @router.post("/v1/responses")
    @router.post("/responses", include_in_schema=False)
    async def responses(request: Request) -> Response:
        return await _execute(request, "openai-responses")

    @router.post("/v1/messages")
    @router.post("/messages", include_in_schema=False)
    async def messages(request: Request) -> Response:
        return await _execute(request, "anthropic")

    @router.get("/v1/models")
    @router.get("/models", include_in_schema=False)
    async def models(request: Request) -> Response:
        gateway: Gateway | None = request.app.state.gateway
        if gateway is None or not request.app.state.ready:
            return JSONResponse(
                error_body("openai-chat", "Ferry is not ready", "service_unavailable"),
                status_code=503,
            )
        return JSONResponse(gateway.models())

    return router
