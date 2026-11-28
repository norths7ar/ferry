"""Same-origin hosting for the optional production web build."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.routing import Match, Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from backend.config import PROJECT_ROOT

# A missing backend route must remain a backend 404/405, never an HTML page.
BACKEND_PREFIXES = (
    "api",
    "v1",
    "chat",
    "responses",
    "messages",
    "models",
    "health",
    "docs",
    "redoc",
    "openapi.json",
)


class FrontendFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        normalized = path.replace("\\", "/").strip("/")
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            # Only client-side page routes fall back. Missing JS, CSS, images,
            # traversal attempts and non-GET requests retain normal errors.
            if (
                error.status_code != 404
                or Path(normalized).suffix
                or normalized == "assets"
                or normalized.startswith("assets/")
                or ".." in normalized.split("/")
            ):
                raise
            response = await super().get_response("index.html", scope)
            response.headers["Cache-Control"] = "no-cache"
            return response


class FrontendMount(Mount):
    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        path = scope.get("path", "").removeprefix(scope.get("root_path", ""))
        normalized = path.replace("\\", "/").strip("/")
        if normalized.split("/", 1)[0] in BACKEND_PREFIXES:
            # Do not claim a full match over a backend method-mismatch. The
            # parent router retains its original 404, 405 and slash redirects.
            return Match.NONE, {}
        return super().matches(scope)


def mount_frontend(application: FastAPI, directory: Path | None = None) -> None:
    """Register last, after every backend route; do nothing without a build."""
    build_dir = directory if directory is not None else PROJECT_ROOT / "frontend" / "dist"
    if build_dir.is_dir() and (build_dir / "index.html").is_file():
        application.router.routes.append(
            FrontendMount("/", app=FrontendFiles(directory=build_dir), name="frontend")
        )
