"""Generation endpoint address resolution across supported protocols."""

from urllib.parse import quote, urlsplit

from backend.storage import ProviderRecord

from .registry import Protocol, matched_destination, validate_provider


def generation_endpoint(
    provider: ProviderRecord,
    native_model_id: str,
    *,
    stream: bool,
    protocol: Protocol | None = None,
) -> str:
    validate_provider(provider)
    parsed = urlsplit(provider.base_url)
    path = parsed.path.rstrip("/")
    effective_protocol = protocol or provider.protocol
    known = matched_destination(provider)
    if effective_protocol == "google-genai":
        model = quote(native_model_id.removeprefix("models/"), safe="")
        method = "streamGenerateContent" if stream else "generateContent"
        path += f"/models/{model}:{method}"
    elif provider.kind == "chatgpt":
        path += "/responses"
    elif known and provider.kind == "deepseek" and effective_protocol == "openai-responses":
        path = "/responses"
    elif known and provider.kind in {"deepseek", "mimo"} and effective_protocol == "anthropic":
        path = "/anthropic/v1/messages"
    elif effective_protocol == "openai-chat":
        if not path and known and provider.kind == "openai":
            path = "/v1"
        path = path.removesuffix("/chat/completions") + "/chat/completions"
    elif effective_protocol == "openai-responses":
        path = path.removesuffix("/responses")
        if not path:
            path = "/v1"
        path += "/responses"
    else:
        path = path.removesuffix("/messages")
        if not path.endswith("/v1"):
            path += "/v1"
        path += "/messages"
    address = parsed._replace(path=path, fragment="").geturl()
    if effective_protocol == "google-genai" and stream:
        import httpx

        address = str(httpx.URL(address).copy_merge_params({"alt": "sse"}))
    return address
