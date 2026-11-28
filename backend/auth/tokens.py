"""ChatGPT token validation and safe errors.

Adapted from OpenCodex auth/tokens.py, MIT; see THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import base64
import json
import math
import re
import secrets
import time
from dataclasses import dataclass, field
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field

TERMINAL_CODES = {
    "invalid_grant",
    "refresh_token_reused",
    "refresh_token_expired",
    "refresh_token_invalidated",
    "token_invalidated",
    "account_deactivated",
    "deactivated_workspace",
}


class AuthorizationRequired(ValueError):
    """The single subscription account must be authorized again."""


class InvalidTokenResponse(ValueError):
    """The token endpoint returned no usable credential; existing data is retained."""


class AccountChanged(AuthorizationRequired):
    """A refresh must never silently replace the account of an in-flight request."""


@dataclass(frozen=True, slots=True)
class AccessToken:
    access: str = field(repr=False)
    account_id: str
    installation_id: str = field(repr=False)
    generation: str = field(repr=False)
    expires: float


class Credential(BaseModel):
    """Private DPAPI payload, not a public status or management DTO."""

    model_config = ConfigDict(strict=True, extra="forbid")
    access: str = Field(min_length=1, repr=False)
    refresh: str = Field(repr=False)
    account_id: str = Field(min_length=1)
    installation_id: str = Field(min_length=1, repr=False)
    generation: str = Field(min_length=1, repr=False)
    expires: float = Field(allow_inf_nan=False)
    needs_reauth: bool = False
    account_label: str | None = None

    def access_token(self) -> AccessToken:
        return AccessToken(
            self.access, self.account_id, self.installation_id, self.generation, self.expires
        )


def object_value(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise InvalidTokenResponse("ChatGPT returned an invalid response object.")
    return {key: item for key, item in value.items()}


def claims(token: object) -> dict[str, object]:
    # Claims are metadata from an HTTPS token response, not JWT authentication proof.
    if not isinstance(token, str):
        return {}
    try:
        part = token.split(".")[1]
        return object_value(json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))))
    except ValueError, IndexError, TypeError:
        return {}


def account_label(payload: dict[str, object]) -> str | None:
    """Extract display-only metadata and discard the unmasked account address."""
    for token in (payload.get("id_token"), payload.get("access_token")):
        parsed = claims(token)
        profile = parsed.get("https://api.openai.com/profile")
        email = parsed.get("email")
        if not email and isinstance(profile, dict):
            email = profile.get("email")
        if isinstance(email, str) and len(email) <= 254:
            local, separator, domain = email.rpartition("@")
            if (
                separator
                and local
                and local[0].isascii()
                and local[0].isalnum()
                and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", domain)
                and "." in domain
            ):
                return f"{local[0]}***@{domain.lower()}"
    return None


def credentials(payload: dict[str, object], previous: Credential | None = None) -> Credential:
    access = payload.get("access_token")
    if not isinstance(access, str) or not access:
        raise InvalidTokenResponse("ChatGPT token response is missing its access token.")
    account: str | None = None
    for token in (payload.get("id_token"), access):
        parsed = claims(token)
        nested = parsed.get("https://api.openai.com/auth")
        candidate = parsed.get("chatgpt_account_id")
        if not candidate and isinstance(nested, dict):
            candidate = nested.get("chatgpt_account_id")
        if isinstance(candidate, str) and candidate.strip():
            account = candidate
            break
    account = account or (previous.account_id if previous else None)
    if not account:
        raise InvalidTokenResponse("ChatGPT token response is missing its account identity.")
    if previous and previous.account_id != account:
        raise AccountChanged("ChatGPT refresh returned a different account; sign in again.")
    expires = payload.get("expires_in", 3600)
    if (
        isinstance(expires, bool)
        or not isinstance(expires, int | float)
        or not math.isfinite(expires)
        or not 0 <= expires < 10**9
    ):
        expires = 3600
    refresh = payload.get("refresh_token")
    if not isinstance(refresh, str) or not refresh:
        refresh = previous.refresh if previous else ""
    return Credential(
        access=access,
        refresh=refresh,
        account_id=account,
        expires=time.time() + expires,
        generation=secrets.token_hex(16),
        installation_id=previous.installation_id if previous else str(uuid4()),
        account_label=account_label(payload) or (previous.account_label if previous else None),
    )


class TokenError(ValueError):
    def __init__(self, status: int, code: str | None = None, *, description: str = "") -> None:
        self.terminal = status in {400, 401, 403} and (
            code in TERMINAL_CODES
            or (
                status == 400
                and code is None
                and any(
                    word in description.lower() for word in ("invalidated", "revoked", "expired")
                )
            )
        )
        super().__init__(f"ChatGPT authorization failed: HTTP {status}")


def token_error(response: httpx.Response) -> TokenError:
    try:
        if len(response.content) <= 16_384:
            payload = object_value(response.json())
            code = payload.get("error")
            description = payload.get("error_description")
            description = description if isinstance(description, str) else ""
            if isinstance(code, dict):
                message = code.get("message")
                if isinstance(message, str):
                    description = f"{message} {description}"
                code = code.get("code")
            if code is None or isinstance(code, str):
                normalized_code = code.strip() if isinstance(code, str) else None
                return TokenError(
                    response.status_code,
                    normalized_code or None,
                    description=description,
                )
    except ValueError:
        pass
    return TokenError(response.status_code)
