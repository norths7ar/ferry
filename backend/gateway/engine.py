"""Native forwarding and IR-based cross-protocol execution with one upstream lifetime."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import suppress
from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from fastapi.responses import Response, StreamingResponse
from pydantic import TypeAdapter, ValidationError

from backend.auth import AuthorizationRequired, InvalidTokenResponse, TokenError
from backend.protocols.ir import JsonObject, Message, ProtocolError, RequestIR, ResponseIR, Usage
from backend.protocols.requests import encode_request, parse_request
from backend.protocols.responses import encode_response, parse_response
from backend.protocols.stream_decode import decode_stream
from backend.protocols.stream_encode import StreamEncoder
from backend.protocols.stream_observe import NativeObserver
from backend.protocols.stream_types import StreamAccumulator, usage_from
from backend.providers import OutboundHTTP, ProviderRequestError
from backend.providers.chatgpt import subscription_body
from backend.providers.generation import generation_endpoint
from backend.providers.registry import Protocol
from backend.storage import ModelRecord, ProviderRecord, RequestRecord, Storage

from .history import Binding, ResponseHistory
from .opaque import OpaqueCalls
from .routing import resolve

JSON_OBJECT = TypeAdapter(JsonObject)


def json_bytes(value: JsonObject) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def object_body(raw: bytes) -> JsonObject:
    try:
        return JSON_OBJECT.validate_json(raw)
    except ValidationError:
        raise ProtocolError(
            "Upstream did not return a JSON object", code="invalid_upstream_response", status=502
        ) from None


def error_body(protocol: Protocol, message: str, code: str) -> JsonObject:
    if protocol == "anthropic":
        return {"type": "error", "error": {"type": code, "message": message}}
    return {"error": {"type": code, "code": code, "message": message}}


class ManagedStreamingResponse(StreamingResponse):
    """Monitor disconnect on every ASGI version and close the owned iterator promptly."""

    def __init__(
        self, content: AsyncIterator[bytes], finalize: Callable[[], Awaitable[None]]
    ) -> None:
        super().__init__(
            content, media_type="text/event-stream", headers={"Cache-Control": "no-store"}
        )
        self.finalize = finalize

    async def __call__(self, scope, receive, send) -> None:
        sender = asyncio.create_task(self.stream_response(send))
        disconnected = asyncio.create_task(self.listen_for_disconnect(receive))
        try:
            completed, _ = await asyncio.wait(
                (sender, disconnected), return_when=asyncio.FIRST_COMPLETED
            )
            if sender in completed:
                await sender
        except OSError:
            # A failed socket send is a disconnect, not an upstream retry opportunity.
            pass
        finally:
            for task in (sender, disconnected):
                if not task.done():
                    task.cancel()
            await asyncio.gather(sender, disconnected, return_exceptions=True)
            closer = getattr(self.body_iterator, "aclose", None)
            try:
                if closer is not None:
                    await closer()
            finally:
                await self.finalize()
        if self.background is not None:
            await self.background()


class Gateway:
    def __init__(self, storage: Storage, outbound: OutboundHTTP) -> None:
        self.storage = storage
        self.outbound = outbound
        self.history = ResponseHistory()
        self.opaque = OpaqueCalls()

    def close(self) -> None:
        self.history.clear()
        self.opaque.clear()

    def models(self) -> JsonObject:
        return {
            "object": "list",
            "data": [
                {
                    "id": item.public_id,
                    "object": "model",
                    "created": 0,
                    "owned_by": item.provider_slug,
                }
                for item in self.storage.models.list()
                if item.visible
            ],
        }

    def _binding(
        self, provider: ProviderRecord, model: ModelRecord, upstream_protocol: Protocol
    ) -> Binding:
        if provider.kind == "chatgpt":
            status = self.outbound.chatgpt.status(provider.id)
            identity = status.account_id or "signed-out"
        else:
            credential = self.storage.credentials.get(provider.id, "api_key") or b""
            identity = hashlib.sha256(credential).hexdigest()
        return Binding(
            provider.id,
            model.native_model_id,
            upstream_protocol + "\0" + provider.base_url,
            identity,
        )

    def _check_images(self, model: ModelRecord, value: JsonObject) -> None:
        sources = self.storage.models.sources(model.route_id)
        explicit = any(
            "input_modalities" in layer.model_fields_set
            for layer in (sources.manual, sources.discovered, sources.static)
        )
        if not explicit or "image" in model.input_modalities:
            return
        pending = list(value.values())
        while pending:
            item = pending.pop()
            if isinstance(item, dict):
                if item.get("type") in {"image", "image_url", "input_image"}:
                    raise ProtocolError(
                        "The target model does not advertise image input",
                        code="unsupported_modality",
                    )
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)

    async def execute(
        self, protocol: Protocol, body: JsonObject, *, headers: Mapping[str, str] | None = None
    ) -> Response:
        requested = body.get("model")
        if not isinstance(requested, str) or not requested:
            raise ProtocolError("A model route is required", code="invalid_request")
        if "stream" in body and not isinstance(body["stream"], bool):
            raise ProtocolError("stream must be a boolean", code="invalid_request")
        provider, model, upstream_protocol = resolve(self.storage, requested)
        binding = self._binding(provider, model, upstream_protocol)
        expanded = (
            self.history.expand(body, binding) if protocol == "openai-responses" else deepcopy(body)
        )
        self._check_images(model, expanded)
        native = protocol == upstream_protocol
        stream = body.get("stream") is True
        history_messages: list[Message] | None = None
        if native:
            outgoing = deepcopy(expanded)
            outgoing["model"] = model.native_model_id
        else:
            request_ir = parse_request(protocol, expanded)
            if protocol == "openai-responses":
                current = deepcopy(body)
                previous_id = current.pop("previous_response_id", None)
                previous_messages = (
                    self.history.ir_messages(previous_id, binding)
                    if isinstance(previous_id, str)
                    else None
                )
                if previous_messages is not None:
                    request_ir = parse_request(protocol, current)
                    request_ir.messages = previous_messages + request_ir.messages
                history_body = deepcopy(current if previous_messages is not None else expanded)
                history_body.pop("instructions", None)
                history_messages = (previous_messages or []) + parse_request(
                    protocol, history_body
                ).messages
            self.opaque.restore(binding, request_ir)
            if history_messages is not None:
                self.opaque.restore(binding, RequestIR(history_messages))
            outgoing = encode_request(upstream_protocol, request_ir, model.native_model_id)
        if provider.kind == "chatgpt":
            outgoing = subscription_body(outgoing)
        upstream_stream = stream or provider.kind == "chatgpt"
        address = generation_endpoint(
            provider, model.native_model_id, stream=upstream_stream, protocol=upstream_protocol
        )
        request_id = "req_" + uuid4().hex
        response_id = "resp_" + uuid4().hex
        started = time.monotonic()
        started_at = datetime.now(UTC).isoformat()
        usage = Usage()
        state = "error"
        error_code: str | None = "upstream_error"
        upstream: httpx.Response | None = None
        transferred = False

        def record() -> None:
            self.storage.requests.add(
                RequestRecord(
                    request_id,
                    started_at,
                    provider.id,
                    model.native_model_id,
                    state,
                    (time.monotonic() - started) * 1000,
                    usage.input_tokens,
                    usage.output_tokens,
                    usage.reasoning_tokens,
                    usage.cached_input_tokens,
                    error_code,
                )
            )

        def remember(value: JsonObject, result: ResponseIR | None = None) -> None:
            if (
                self.storage.providers.get(provider.id) != provider
                or self._binding(provider, model, upstream_protocol) != binding
            ):
                return
            if result is not None:
                self.opaque.save(binding, result)
            identifier = value.get("id")
            if protocol == "openai-responses" and isinstance(identifier, str):
                ir_messages = None
                if history_messages is not None and result is not None:
                    ir_messages = history_messages + [Message("assistant", deepcopy(result.blocks))]
                self.history.save(identifier, binding, expanded, value, ir_messages=ir_messages)

        try:
            upstream = await self.outbound.open_stream(
                provider,
                "POST",
                address,
                content=json_bytes(outgoing),
                headers=headers,
                protocol=upstream_protocol,
            )
            if not 200 <= upstream.status_code < 300:
                raw = await upstream.aread()
                with suppress(ProtocolError):
                    usage = usage_from(upstream_protocol, object_body(raw))
                error_code = "upstream_http_error"
                if native and upstream.status_code >= 400:
                    return Response(
                        raw,
                        status_code=upstream.status_code,
                        media_type=upstream.headers.get("content-type", "application/json"),
                    )
                raise ProtocolError(
                    "Upstream rejected the generation request",
                    code=error_code,
                    status=upstream.status_code if upstream.status_code >= 400 else 502,
                )

            if stream:
                source = upstream
                recorded = False
                stream_started = False

                async def finalize() -> None:
                    nonlocal recorded, state, error_code
                    if recorded:
                        return
                    recorded = True
                    if not stream_started:
                        state, error_code = "cancelled", "client_disconnected"
                    try:
                        await source.aclose()
                    finally:
                        record()

                async def produce() -> AsyncIterator[bytes]:
                    nonlocal usage, state, error_code, stream_started
                    stream_started = True
                    encoder = StreamEncoder(protocol, requested, response_id=response_id)
                    try:
                        if native:
                            observer = NativeObserver(upstream_protocol)
                            async for chunk in source.aiter_bytes():
                                observer.feed(chunk)
                                usage = observer.usage
                                yield chunk
                            observer.finish()
                            usage = observer.usage
                            if observer.error:
                                state, error_code = "error", "upstream_stream_error"
                            elif not observer.terminal:
                                raise ProtocolError(
                                    "Upstream stream ended without a terminal event",
                                    code="incomplete_stream",
                                    status=502,
                                )
                            else:
                                state, error_code = "completed", None
                                if observer.response_snapshot is not None:
                                    remember(observer.response_snapshot)
                        else:
                            accumulator = StreamAccumulator()
                            for chunk in encoder.start():
                                yield chunk
                            async for event in decode_stream(
                                upstream_protocol, source.aiter_bytes()
                            ):
                                accumulator.feed(event)
                                usage = accumulator.usage
                                for chunk in encoder.feed(event):
                                    yield chunk
                            for chunk in encoder.finish():
                                yield chunk
                            result = accumulator.response()
                            usage = result.usage
                            remember(
                                encode_response(
                                    protocol, result, requested, response_id=response_id
                                ),
                                result,
                            )
                            state, error_code = "completed", None
                    except asyncio.CancelledError, GeneratorExit:
                        state, error_code = "cancelled", "client_disconnected"
                        raise
                    except ProtocolError as error:
                        state, error_code = "error", error.code
                        for chunk in encoder.error(str(error), error.code):
                            yield chunk
                    except httpx.HTTPError, ProviderRequestError:
                        state, error_code = "error", "upstream_transport_error"
                        for chunk in encoder.error("Upstream stream failed", error_code):
                            yield chunk
                    finally:
                        await finalize()

                transferred = True
                return ManagedStreamingResponse(produce(), finalize)

            if upstream_stream:
                result: ResponseIR | None = None
                if native:
                    observer = NativeObserver(upstream_protocol)
                    async for chunk in upstream.aiter_bytes():
                        observer.feed(chunk)
                        usage = observer.usage
                    observer.finish()
                    usage = observer.usage
                    if (
                        observer.error
                        or not observer.terminal
                        or observer.response_snapshot is None
                    ):
                        raise ProtocolError(
                            "Upstream did not complete a response",
                            code="incomplete_stream",
                            status=502,
                        )
                    result_body = observer.response_snapshot
                else:
                    accumulator = StreamAccumulator()
                    async for event in decode_stream(upstream_protocol, upstream.aiter_bytes()):
                        accumulator.feed(event)
                        usage = accumulator.usage
                    result = accumulator.response()
                    usage = result.usage
                    result_body = encode_response(
                        protocol, result, requested, response_id=response_id
                    )
                remember(result_body, result)
                state, error_code = "completed", None
                return Response(json_bytes(result_body), media_type="application/json")

            raw = await upstream.aread()
            if native:
                # JSON is only inspected beside the byte-preserving native response path.
                try:
                    value = object_body(raw)
                    usage = usage_from(upstream_protocol, value)
                    remember(value)
                    failed = value.get("error") is not None or value.get("status") in {
                        "failed",
                        "cancelled",
                    }
                except ProtocolError:
                    failed = False
                state, error_code = ("error", "upstream_error") if failed else ("completed", None)
                return Response(
                    raw,
                    status_code=upstream.status_code,
                    media_type=upstream.headers.get("content-type", "application/json"),
                )
            value = object_body(raw)
            usage = usage_from(upstream_protocol, value)
            result = parse_response(upstream_protocol, value)
            usage = result.usage
            result_body = encode_response(protocol, result, requested, response_id=response_id)
            remember(result_body, result)
            state, error_code = "completed", None
            return Response(json_bytes(result_body), media_type="application/json")
        except asyncio.CancelledError:
            state, error_code = "cancelled", "client_disconnected"
            raise
        except ProtocolError as error:
            error_code = error.code
            raise
        except AuthorizationRequired:
            error_code = "authentication_required"
            raise ProtocolError(
                "The provider requires authentication", code=error_code, status=401
            ) from None
        except TokenError as error:
            error_code = (
                "authentication_required" if error.terminal else "authentication_unavailable"
            )
            raise ProtocolError(
                "Provider authentication is unavailable",
                code=error_code,
                status=401 if error.terminal else 503,
            ) from None
        except httpx.HTTPError, ProviderRequestError, InvalidTokenResponse:
            error_code = "upstream_transport_error"
            raise ProtocolError("Upstream request failed", code=error_code, status=502) from None
        finally:
            if not transferred:
                try:
                    if upstream is not None:
                        await upstream.aclose()
                finally:
                    record()
