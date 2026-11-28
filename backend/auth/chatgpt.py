"""Independent single-account ChatGPT OAuth and refresh lifecycle.

Protocol details adapted from OpenCodex auth/chatgpt.py, MIT;
see THIRD_PARTY_NOTICES.md. Ferry owns all credentials and callback state.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import math
import secrets
import sqlite3
import time
import webbrowser
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID, uuid4

import httpx
from pydantic import ValidationError

from backend.storage import Storage

from .tokens import (
    AccessToken,
    AccountChanged,
    AuthorizationRequired,
    Credential,
    InvalidTokenResponse,
    TokenError,
    credentials,
    object_value,
    token_error,
)

CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
AUTH_ROOT = "https://auth.openai.com"
TOKEN_URL = AUTH_ROOT + "/oauth/token"
CALLBACK = "http://localhost:1455/auth/callback"
DEVICE_CALLBACK = AUTH_ROOT + "/deviceauth/callback"
DEVICE_URL = AUTH_ROOT + "/codex/device"
CREDENTIAL_NAME = "chatgpt.oauth"
type FlowState = Literal["idle", "pending", "done", "cancelled", "failed"]


@dataclass(frozen=True, slots=True)
class AuthStatus:
    logged_in: bool
    needs_reauth: bool
    account_id: str | None
    expires_at: float | None
    flow_state: FlowState
    error: str | None = None
    credential_unavailable: bool = False
    account_label: str | None = None


@dataclass(frozen=True, slots=True)
class LoginPrompt:
    """One-time login instructions, deliberately separate from public status."""

    url: str = field(repr=False)
    device_code: str | None = field(default=None, repr=False)
    manual_callback: bool = False
    browser_launch: Literal["skipped", "started", "failed"] = "skipped"


@dataclass(slots=True)
class _Flow:
    provider_id: str
    code: asyncio.Future[str] = field(repr=False)
    revision: int
    reauth_account_id: str | None = None
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    state: FlowState = "pending"
    nonce: str = field(default="", repr=False)
    prompt: LoginPrompt | None = field(default=None, repr=False)
    error: str | None = None
    task: asyncio.Task[None] | None = field(default=None, repr=False)


class ChatGPTAuth:
    """One event-loop-owned account and lock; the caller owns the HTTP client."""

    def __init__(self, storage: Storage, client: httpx.AsyncClient) -> None:
        self.storage = storage
        self.client = client
        self._token_lock = asyncio.Lock()
        self._control_lock = asyncio.Lock()
        self._flow: _Flow | None = None
        self._revision = 0
        self._closed = False

    def _check_provider(self, provider_id: str) -> None:
        providers = [
            provider for provider in self.storage.providers.list() if provider.kind == "chatgpt"
        ]
        if len(providers) != 1 or providers[0].id != provider_id:
            raise ValueError("ChatGPT authentication requires one subscription provider.")
        if self._closed:
            raise RuntimeError("ChatGPT authentication is closed.")

    def _load(self, provider_id: str) -> Credential | None:
        try:
            raw = self.storage.credentials.get(provider_id, CREDENTIAL_NAME)
            return Credential.model_validate_json(raw) if raw is not None else None
        except ValidationError, ValueError, RuntimeError:
            # Pydantic and DPAPI exception text can contain inputs; never propagate it.
            raise AuthorizationRequired(
                "Stored ChatGPT authorization is unavailable; sign in again."
            ) from None

    def _save(self, provider_id: str, credential: Credential) -> None:
        self.storage.credentials.set(
            provider_id, CREDENTIAL_NAME, credential.model_dump_json().encode()
        )

    def _installation_id(self, provider_id: str) -> str:
        """Preserve this installation across logout without retaining account tokens."""
        name = "chatgpt.installation"
        raw = self.storage.credentials.get(provider_id, name)
        if raw is not None:
            try:
                return str(UUID(raw.decode()))
            except ValueError:
                raise AuthorizationRequired(
                    "Stored ChatGPT installation identity is invalid."
                ) from None
        identifier = str(uuid4())
        self.storage.credentials.set(provider_id, name, identifier.encode())
        return identifier

    def status(self, provider_id: str) -> AuthStatus:
        self._check_provider(provider_id)
        unavailable = False
        try:
            saved = self._load(provider_id)
        except AuthorizationRequired:
            saved = None
            unavailable = True
        flow = self._flow if self._flow and self._flow.provider_id == provider_id else None
        pending = flow is not None and flow.state == "pending"
        return AuthStatus(
            logged_in=bool(saved and not saved.needs_reauth and not pending),
            needs_reauth=bool(saved and saved.needs_reauth),
            account_id=saved.account_id if saved else None,
            expires_at=saved.expires if saved else None,
            flow_state=flow.state if flow else "idle",
            error=flow.error if flow else None,
            credential_unavailable=unavailable,
            account_label=saved.account_label if saved else None,
        )

    async def _token_request(
        self, body: dict[str, str], *, form: bool = False
    ) -> dict[str, object]:
        try:
            response = await self.client.post(
                TOKEN_URL,
                data=body if form else None,
                json=None if form else body,
                follow_redirects=False,
            )
        except httpx.HTTPError:
            raise InvalidTokenResponse(
                "ChatGPT token service is temporarily unavailable."
            ) from None
        if not response.is_success:
            raise token_error(response)
        try:
            return object_value(response.json())
        except ValueError:
            raise InvalidTokenResponse("ChatGPT returned an invalid token response.") from None

    async def token(
        self,
        provider_id: str,
        *,
        rejected_access: str | None = None,
        expected_account_id: str | None = None,
    ) -> AccessToken:
        self._check_provider(provider_id)
        async with self._token_lock:
            self._check_provider(provider_id)
            saved = self._load(provider_id)
            if not saved or saved.needs_reauth:
                raise AuthorizationRequired("Sign in to Ferry's ChatGPT provider first.")
            if expected_account_id is not None and saved.account_id != expected_account_id:
                raise AccountChanged("The ChatGPT account changed; retry the request.")
            force = rejected_access is not None and saved.access == rejected_access
            if not force and saved.expires > time.time() + 60:
                return saved.access_token()
            if not saved.refresh:
                self._save(provider_id, saved.model_copy(update={"needs_reauth": True}))
                raise AuthorizationRequired("ChatGPT authorization expired; sign in again.")
            revision = self._revision
            try:
                payload = await self._token_request(
                    {
                        "client_id": CLIENT_ID,
                        "grant_type": "refresh_token",
                        "refresh_token": saved.refresh,
                    }
                )
                renewed = credentials(payload, saved)
            except (TokenError, AccountChanged) as exc:
                if self._revision == revision and (isinstance(exc, AccountChanged) or exc.terminal):
                    self._save(provider_id, saved.model_copy(update={"needs_reauth": True}))
                raise
            if self._revision != revision or self._closed:
                raise AuthorizationRequired("ChatGPT authorization changed while refreshing.")
            self._check_provider(provider_id)
            self._save(provider_id, renewed)
            return renewed.access_token()

    async def mark_needs_reauth(self, provider_id: str, expected_generation: str) -> bool:
        async with self._token_lock:
            self._check_provider(provider_id)
            saved = self._load(provider_id)
            if saved is None or saved.generation != expected_generation:
                return False
            self._save(provider_id, saved.model_copy(update={"needs_reauth": True}))
            return True

    async def _cancel_flow(self) -> None:
        flow = self._flow
        if flow and flow.state == "pending":
            flow.state = "cancelled"
            if flow.task:
                flow.task.cancel()
                await asyncio.gather(flow.task, return_exceptions=True)
            if not flow.code.done():
                flow.code.cancel()
            flow.ready.set()

    async def cancel(self) -> None:
        async with self._control_lock:
            await self._cancel_flow()

    async def logout(self, provider_id: str) -> None:
        async with self._control_lock:
            self._check_provider(provider_id)
            # Invalidate a refresh before awaiting its lock, so its late response cannot save.
            self._revision += 1
            await self._cancel_flow()
            async with self._token_lock:
                self.storage.credentials.delete(provider_id, CREDENTIAL_NAME)
                self._flow = None

    async def close(self) -> None:
        async with self._control_lock:
            self._closed = True
            self._revision += 1
            await self._cancel_flow()
            async with self._token_lock:
                pass

    async def start(
        self,
        provider_id: str,
        *,
        device: bool = False,
        open_browser: bool = False,
        reauth_account_id: str | None = None,
    ) -> LoginPrompt:
        async with self._control_lock:
            self._check_provider(provider_id)
            if reauth_account_id is not None:
                saved = self._load(provider_id)
                if saved is None or saved.account_id != reauth_account_id:
                    raise AccountChanged("The selected ChatGPT account is not active.")
            await self._cancel_flow()
            flow = _Flow(
                provider_id,
                asyncio.get_running_loop().create_future(),
                self._revision,
                reauth_account_id,
            )
            self._flow = flow
            flow.task = asyncio.create_task(self._run(flow, device))
        await flow.ready.wait()
        if flow.state in {"failed", "cancelled"} or flow.prompt is None:
            raise ValueError(flow.error or "ChatGPT login was cancelled.")
        prompt = flow.prompt
        if open_browser and not device:
            try:
                opened = await asyncio.to_thread(webbrowser.open, prompt.url)
            except OSError, webbrowser.Error:
                opened = False
            return LoginPrompt(
                prompt.url,
                manual_callback=prompt.manual_callback,
                browser_launch="started" if opened else "failed",
            )
        return prompt

    def submit(self, callback_url: str) -> None:
        flow = self._flow
        if flow is None or flow.state != "pending" or not flow.nonce:
            raise ValueError("No browser login is waiting for a callback.")
        try:
            parsed = urlsplit(callback_url)
            valid = (
                parsed.scheme == "http"
                and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                and parsed.port == 1455
                and parsed.path == "/auth/callback"
                and parsed.username is None
                and parsed.password is None
                and not parsed.fragment
            )
            query = parse_qs(parsed.query)
        except ValueError:
            raise ValueError("Paste the complete callback URL from this login.") from None
        if not valid or len(query.get("state", [])) != 1:
            raise ValueError("Paste the complete callback URL from this login.")
        if not secrets.compare_digest(query["state"][0], flow.nonce):
            raise ValueError("The callback belongs to a different login.")
        if flow.code.done():
            raise ValueError("This login callback has already been submitted.")
        if query.get("error"):
            flow.code.set_exception(ValueError("ChatGPT authorization was declined."))
            return
        if len(query.get("code", [])) != 1:
            raise ValueError("The callback URL is missing its authorization code.")
        flow.code.set_result(query["code"][0])

    async def _browser_grant(self, flow: _Flow) -> dict[str, object]:
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        flow.nonce = secrets.token_urlsafe(32)
        writers: set[asyncio.StreamWriter] = set()

        async def callback(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            writers.add(writer)
            try:
                request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
                method, path, _ = request.split(b"\r\n", 1)[0].decode("ascii").split(" ", 2)
                if method != "GET" or self._flow is not flow:
                    raise ValueError("Invalid callback")
                self.submit("http://localhost:1455" + path)
                message, status = "Authorization received. Return to Ferry.", "200 OK"
            except (
                TimeoutError,
                ValueError,
                UnicodeError,
                asyncio.IncompleteReadError,
                asyncio.LimitOverrunError,
            ):
                message, status = "Invalid callback. Return to Ferry and retry.", "400 Bad Request"
            try:
                content = message.encode()
                writer.write(
                    f"HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(content)}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n".encode()
                    + content
                )
                await writer.drain()
            except OSError:
                pass
            finally:
                writer.close()
                writers.discard(writer)

        listeners: list[asyncio.Server] = []
        try:
            for host in ("127.0.0.1", "::1"):
                with suppress(OSError):
                    listeners.append(await asyncio.start_server(callback, host, 1455, limit=16384))
            flow.prompt = LoginPrompt(
                AUTH_ROOT
                + "/oauth/authorize?"
                + urlencode(
                    {
                        "response_type": "code",
                        "client_id": CLIENT_ID,
                        "redirect_uri": CALLBACK,
                        "scope": "openid profile email offline_access api.connectors.read api.connectors.invoke",
                        "code_challenge": challenge,
                        "code_challenge_method": "S256",
                        "state": flow.nonce,
                        "codex_cli_simplified_flow": "true",
                        "originator": "codex_cli_rs",
                        "id_token_add_organizations": "true",
                        "prompt": "login",
                    }
                ),
                manual_callback=not listeners,
            )
            flow.ready.set()
            code = await asyncio.wait_for(flow.code, 300)
            return await self._token_request(
                {
                    "grant_type": "authorization_code",
                    "client_id": CLIENT_ID,
                    "code": code,
                    "redirect_uri": CALLBACK,
                    "code_verifier": verifier,
                },
                form=True,
            )
        finally:
            for listener in listeners:
                listener.close()
                await listener.wait_closed()
            for writer in tuple(writers):
                writer.close()

    async def _device_grant(self, flow: _Flow) -> dict[str, object]:
        response = await self.client.post(
            AUTH_ROOT + "/api/accounts/deviceauth/usercode",
            json={"client_id": CLIENT_ID},
            follow_redirects=False,
        )
        if not response.is_success:
            raise ValueError("ChatGPT device authorization request failed.")
        data = object_value(response.json())
        device_id, user_code = (
            data.get("device_auth_id"),
            data.get("user_code") or data.get("usercode"),
        )
        if (
            not isinstance(device_id, str)
            or not device_id
            or not isinstance(user_code, str)
            or not user_code
        ):
            raise ValueError("ChatGPT device authorization response is missing required fields.")
        raw_interval = data.get("interval", 5)
        try:
            interval = float(raw_interval) if isinstance(raw_interval, str | int | float) else 5
            interval = max(1, min(900, interval)) if math.isfinite(interval) and interval > 0 else 5
        except ValueError:
            interval = 5
        flow.prompt = LoginPrompt(DEVICE_URL, device_code=user_code)
        flow.ready.set()
        async with asyncio.timeout(900):
            while True:
                response = await self.client.post(
                    AUTH_ROOT + "/api/accounts/deviceauth/token",
                    json={"device_auth_id": device_id, "user_code": user_code},
                    follow_redirects=False,
                )
                if response.status_code in {403, 404}:
                    await asyncio.sleep(interval)
                    continue
                if not response.is_success:
                    raise ValueError("ChatGPT device authorization failed.")
                grant = object_value(response.json())
                code, verifier = grant.get("authorization_code"), grant.get("code_verifier")
                if (
                    not isinstance(code, str)
                    or not code
                    or not isinstance(verifier, str)
                    or not verifier
                ):
                    raise ValueError("ChatGPT device grant is missing required fields.")
                return await self._token_request(
                    {
                        "grant_type": "authorization_code",
                        "client_id": CLIENT_ID,
                        "code": code,
                        "code_verifier": verifier,
                        "redirect_uri": DEVICE_CALLBACK,
                    },
                    form=True,
                )

    async def _run(self, flow: _Flow, device: bool) -> None:
        try:
            payload = await (self._device_grant(flow) if device else self._browser_grant(flow))
            credential = credentials(payload)
            if (
                flow.reauth_account_id is not None
                and credential.account_id != flow.reauth_account_id
            ):
                raise AccountChanged("Sign in to the same ChatGPT account to reauthorize it.")
            async with self._token_lock:
                if (
                    self._flow is not flow
                    or flow.state != "pending"
                    or flow.revision != self._revision
                ):
                    return
                self._check_provider(flow.provider_id)
                try:
                    saved = self._load(flow.provider_id)
                except AuthorizationRequired:
                    if flow.reauth_account_id:
                        raise
                    saved = None
                if flow.reauth_account_id and (
                    saved is None or saved.account_id != flow.reauth_account_id
                ):
                    raise AccountChanged(
                        "The account selected for reauthorization is no longer active."
                    )
                credential = credential.model_copy(
                    update={"installation_id": self._installation_id(flow.provider_id)}
                )
                self._save(flow.provider_id, credential)
                flow.state = "done"
        except asyncio.CancelledError:
            raise
        except ValueError, TypeError, OSError, RuntimeError, sqlite3.Error, httpx.HTTPError:
            # No raw response, exception string, token, or callback URL enters public state/logs.
            if flow.state == "pending":
                flow.state = "failed"
                flow.error = (
                    "ChatGPT authorization failed; retry login or use another login method."
                )
        finally:
            flow.ready.set()
