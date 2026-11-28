"""Provider presets, outbound authentication and model inventory discovery."""

from .discovery import DiscoveredModel, ModelDiscovery
from .http import OutboundHTTP, ProviderRequestError
from .registry import PRESETS, create_provider, discovery_url, validate_provider

__all__ = [
    "PRESETS",
    "DiscoveredModel",
    "ModelDiscovery",
    "OutboundHTTP",
    "ProviderRequestError",
    "create_provider",
    "discovery_url",
    "validate_provider",
]
