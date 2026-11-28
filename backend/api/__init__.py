"""Typed management surface, independent of generation wire protocols."""

from fastapi import APIRouter

from .chatgpt import router as chatgpt_router
from .harness import router as harness_router
from .models import router as models_router
from .observations import router as observations_router
from .providers import router as providers_router


def build_management_router() -> APIRouter:
    router = APIRouter(prefix="/api")
    for child in (
        chatgpt_router,
        providers_router,
        models_router,
        observations_router,
        harness_router,
    ):
        router.include_router(child)
    return router
