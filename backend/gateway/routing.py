"""Resolve a public route or an unambiguous native model identifier."""

from backend.protocols.ir import ProtocolError
from backend.providers.registry import PROTOCOLS, Protocol, validate_provider
from backend.storage import ModelRecord, ProviderRecord, Storage


def resolve(storage: Storage, requested_model: str) -> tuple[ProviderRecord, ModelRecord, Protocol]:
    models = storage.models.list()
    matched = next((model for model in models if model.route_id == requested_model), None)
    if matched is None:
        candidates = [model for model in models if model.native_model_id == requested_model]
        if len(candidates) > 1:
            raise ProtocolError(
                "Model identifier is ambiguous; use its route ID", code="ambiguous_model"
            )
        if not candidates:
            raise ProtocolError("Model route does not exist", code="model_not_found", status=404)
        matched = candidates[0]
    provider = storage.providers.get(matched.provider_id)
    if provider is None:
        raise ProtocolError("Model provider does not exist", code="provider_not_found", status=404)
    validate_provider(provider)
    raw_protocol = (
        provider.protocol if provider.kind == "chatgpt" else (matched.protocol or provider.protocol)
    )
    protocol: Protocol | None = next((item for item in PROTOCOLS if item == raw_protocol), None)
    if protocol is None:
        raise ProtocolError("Provider protocol is unsupported")
    return provider, matched, protocol
