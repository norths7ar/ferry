"""Outbound HTTP client and provider authentication headers."""

from collections.abc import Mapping

import httpx

from backend.auth.chatgpt import ChatGPTAuth
from backend.storage import ProviderRecord, Storage

from .registry import Protocol, preset, validate_base_url, validate_provider

API_KEY_NAME = "api_key"
GENERATION_TIMEOUT = httpx.Timeout(connect=10, read=300, write=30, pool=10)
SUBSCRIPTION_HEADERS = (
    "openai-beta",
    "originator",
    "session_id",
    "session-id",
    "thread-id",
    "x-client-request-id",
    "x-codex-beta-features",
    "x-codex-parent-thread-id",
    "x-codex-window-id",
    "x-openai-subagent",
    "x-responsesapi-include-timing-metrics",
    "version",
    "x-openai-internal-codex-responses-lite",
)


class ProviderRequestError(RuntimeError):
    """Safe outbound error without credential-bearing request or response text."""


class OutboundHTTP:
    """Use the lifespan-owned standard HTTP client; never substitute DNS or transports."""

    def __init__(self, client: httpx.AsyncClient, storage: Storage, chatgpt: ChatGPTAuth) -> None:
        self.client = client
        self.storage = storage
        self.chatgpt = chatgpt

    def set_api_key(self, provider: ProviderRecord, key: str | None) -> None:
        validate_provider(provider)
        if provider.kind == "chatgpt":
            raise ValueError("ChatGPT subscription credentials are managed through OAuth")
        if key:
            self.storage.credentials.set(provider.id, API_KEY_NAME, key.encode("utf-8"))
        else:
            self.storage.credentials.delete(provider.id, API_KEY_NAME)

    def _key_headers(
        self,
        provider: ProviderRecord,
        *,
        discovery: bool,
        protocol: Protocol | None = None,
    ) -> dict[str, str]:
        effective_protocol = protocol or provider.protocol
        protected = self.storage.credentials.get(provider.id, API_KEY_NAME)
        try:
            key = protected.decode("utf-8") if protected else ""
        except UnicodeDecodeError:
            raise ProviderRequestError("Stored API key is not valid UTF-8") from None
        if not key and preset(provider.kind).authentication != "optional-key":
            raise ProviderRequestError("This provider requires an API key")
        headers: dict[str, str] = {"content-type": "application/json"}
        if effective_protocol == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
        if key:
            if effective_protocol == "google-genai":
                headers["x-goog-api-key"] = key
            elif effective_protocol == "anthropic" and not (
                discovery and provider.kind in {"deepseek", "mimo"}
            ):
                headers["x-api-key"] = key
            else:
                headers["authorization"] = f"Bearer {key}"
        return headers

    async def request(
        self,
        provider: ProviderRecord,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        content: bytes | None = None,
        discovery: bool = False,
    ) -> httpx.Response:
        return await self._send(
            provider, method, url, params=params, content=content, discovery=discovery
        )

    async def open_stream(
        self,
        provider: ProviderRecord,
        method: str,
        url: str,
        *,
        content: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        protocol: Protocol | None = None,
    ) -> httpx.Response:
        """Return an owned response; callers must close it on completion or cancellation.

        A subscription 401 is retried only before returning any body to the caller.
        The read timeout bounds inactivity, not the duration of a generation.
        """
        if provider.kind == "chatgpt" and "x-codex-turn-state" in httpx.Headers(headers or {}):
            from backend.protocols.ir import ProtocolError

            raise ProtocolError("Unbound ChatGPT turn state cannot be replayed.")
        return await self._send(
            provider, method, url, content=content, incoming=headers, stream=True, protocol=protocol
        )

    async def _send(
        self,
        provider: ProviderRecord,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        content: bytes | None = None,
        discovery: bool = False,
        incoming: Mapping[str, str] | None = None,
        stream: bool = False,
        protocol: Protocol | None = None,
    ) -> httpx.Response:
        validate_provider(provider)
        validate_base_url(url)
        effective_protocol = protocol or provider.protocol
        target = httpx.URL(url)
        if params:
            target = target.copy_merge_params(params)
        subscription = provider.kind == "chatgpt"
        if subscription:
            base = httpx.URL(provider.base_url)
            if (
                (target.scheme, target.host, target.port or 443)
                != (
                    base.scheme,
                    base.host,
                    base.port or 443,
                )
                or not target.path.startswith(base.path.rstrip("/") + "/")
                or any(part in {".", ".."} for part in target.path.split("/"))
            ):
                raise ValueError("Subscription credentials cannot be sent outside its destination")
        credential = await self.chatgpt.token(provider.id) if subscription else None
        source_headers = httpx.Headers(incoming or {})
        for attempt in (0, 1):
            if credential is not None:
                headers = {
                    "content-type": "application/json",
                    "authorization": f"Bearer {credential.access}",
                    "chatgpt-account-id": credential.account_id,
                    "x-codex-installation-id": credential.installation_id,
                    "originator": "codex_cli_rs",
                }
            else:
                headers = self._key_headers(provider, discovery=discovery, protocol=protocol)
            if subscription:
                for name in SUBSCRIPTION_HEADERS:
                    if name in source_headers and name != "originator":
                        headers[name] = source_headers[name]
                headers["accept"] = "text/event-stream" if stream else "application/json"
            elif effective_protocol == "anthropic":
                for name in ("anthropic-version", "anthropic-beta"):
                    if name in source_headers:
                        headers[name] = source_headers[name]
            elif (
                effective_protocol in {"openai-chat", "openai-responses"}
                and "openai-beta" in source_headers
            ):
                headers["openai-beta"] = source_headers["openai-beta"]
            try:
                request = self.client.build_request(
                    method,
                    target,
                    headers=headers,
                    content=content,
                    timeout=GENERATION_TIMEOUT if stream else self.client.timeout,
                )
                response = await self.client.send(request, stream=stream, follow_redirects=False)
            except httpx.HTTPError:
                raise ProviderRequestError("Outbound HTTP request failed") from None
            if response.status_code != 401 or credential is None or attempt:
                return response
            await response.aclose()
            credential = await self.chatgpt.token(
                provider.id,
                rejected_access=credential.access,
                expected_account_id=credential.account_id,
            )
        raise AssertionError("Unreachable request retry state")
