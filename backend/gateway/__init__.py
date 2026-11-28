"""Conversation routing and execution, separate from provider and protocol adapters."""

from .engine import Gateway
from .routes import build_router

__all__ = ["Gateway", "build_router"]
