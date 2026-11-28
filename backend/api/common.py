"""Management contracts and an error boundary that never serializes exception inputs."""

import sqlite3
from collections.abc import Callable, Coroutine
from urllib.parse import SplitResult, urlsplit

import httpx
from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from backend.auth import AuthorizationRequired, ChatGPTAuth, InvalidTokenResponse, TokenError
from backend.catalog import ModelCatalog
from backend.harness.types import HarnessError
from backend.providers import OutboundHTTP, ProviderRequestError
from backend.storage import Storage


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class FieldError(APIModel):
    loc: list[str | int]
    message: str


class ErrorDetail(APIModel):
    code: str
    message: str
    fields: list[FieldError] = Field(default_factory=list)


class ErrorResponse(APIModel):
    error: ErrorDetail


ERROR_RESPONSES: dict[int | str, dict[str, object]] = {
    status: {"model": ErrorResponse, "description": description}
    for status, description in (
        (400, "Invalid operation"),
        (401, "Provider authentication required"),
        (403, "Cross-origin management write rejected"),
        (404, "Resource not found"),
        (409, "Conflicting operation"),
        (422, "Validation failed; values are never echoed"),
        (500, "Internal operation failed"),
        (502, "Upstream operation failed"),
        (503, "Service unavailable"),
    )
}


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message
        super().__init__(message)


def error_response(
    status: int, code: str, message: str, fields: list[FieldError] | None = None
) -> Response:
    return Response(
        ErrorResponse(
            error=ErrorDetail(code=code, message=message, fields=fields or [])
        ).model_dump_json(),
        status_code=status,
        media_type="application/json",
        headers={"Cache-Control": "no-store"},
    )


def _authority(url: SplitResult) -> tuple[str, str | None, int]:
    return url.scheme, url.hostname, url.port or (443 if url.scheme == "https" else 80)


class ManagementRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
        handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                if request.method not in {"GET", "HEAD", "OPTIONS"} and "origin" in request.headers:
                    origin = urlsplit(request.headers["origin"])
                    target = urlsplit(str(request.url))
                    if _authority(origin) != _authority(target) or origin.username is not None:
                        raise APIError(
                            403, "cross_origin_denied", "Management writes require the same origin"
                        )
                response = await handler(request)
                response.headers["Cache-Control"] = "no-store"
                return response
            except APIError as error:
                return error_response(error.status, error.code, error.message)
            except HarnessError as error:
                return error_response(409, error.code, error.message)
            except RequestValidationError as error:
                # Validator messages and ctx can contain secrets too. Only stable messages
                # and declared field locations are public; unknown keys are not echoed.
                fields = []
                for item in error.errors():
                    kind = item["type"]
                    location = list(item["loc"])
                    if kind == "extra_forbidden" and location:
                        location[-1] = "<unknown>"
                    fields.append(
                        FieldError(
                            loc=location,
                            message="Field is required"
                            if kind == "missing"
                            else "Unknown field"
                            if kind == "extra_forbidden"
                            else "Invalid field value",
                        )
                    )
                return error_response(422, "validation_error", "Request validation failed", fields)
            except AuthorizationRequired:
                return error_response(
                    401, "authentication_required", "Provider sign-in is required"
                )
            except TokenError:
                return error_response(502, "authentication_failed", "Provider authorization failed")
            except InvalidTokenResponse, ProviderRequestError, httpx.HTTPError:
                return error_response(502, "upstream_error", "Provider operation failed")
            except KeyError:
                return error_response(404, "not_found", "Resource not found")
            except sqlite3.IntegrityError:
                return error_response(409, "conflict", "The operation conflicts with stored state")
            except ValueError:
                return error_response(
                    400, "invalid_operation", "The requested operation is invalid"
                )
            except HTTPException as error:
                return error_response(
                    error.status_code, "request_error", "Request could not be processed"
                )
            except Exception:
                # Do not let Starlette log raw exception text from credentials or upstreams.
                return error_response(500, "internal_error", "Management operation failed")

        return safe_handler


def get_storage(request: Request) -> Storage:
    value = request.app.state.storage
    if not request.app.state.ready or not isinstance(value, Storage):
        raise APIError(503, "service_unavailable", "Ferry is not ready")
    return value


def get_auth(request: Request) -> ChatGPTAuth:
    get_storage(request)
    value = request.app.state.chatgpt
    if not isinstance(value, ChatGPTAuth):
        raise APIError(503, "service_unavailable", "Authentication is not ready")
    return value


def get_catalog(request: Request) -> ModelCatalog:
    get_storage(request)
    value = request.app.state.catalog
    if not isinstance(value, ModelCatalog):
        raise APIError(503, "service_unavailable", "Model catalog is not ready")
    return value


def get_outbound(request: Request) -> OutboundHTTP:
    get_storage(request)
    value = request.app.state.outbound
    if not isinstance(value, OutboundHTTP):
        raise APIError(503, "service_unavailable", "Provider service is not ready")
    return value
