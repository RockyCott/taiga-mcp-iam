"""Exchange an operator- or browser-supplied password for a Taiga session."""

from __future__ import annotations

from dataclasses import dataclass

import httpx

from taiga_mcp.domain.exceptions import (
    CredentialExpired,
    UnexpectedUpstreamResponse,
    UpstreamUnavailable,
)
from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials


@dataclass(frozen=True, slots=True)
class TaigaLogin:
    user_id: int
    username: str
    credentials: TaigaCredentials


async def login_with_password(
    http: httpx.AsyncClient, base_url: str, username: str, password: str
) -> TaigaLogin:
    try:
        response = await http.post(
            f"{base_url.rstrip('/')}/auth",
            json={"type": "normal", "username": username, "password": password},
        )
    except httpx.RequestError:
        raise UpstreamUnavailable("No fue posible contactar a Taiga") from None
    if response.status_code != 200:
        if response.status_code >= 500 or response.status_code == 429:
            raise UpstreamUnavailable("Taiga sign-in is temporarily unavailable")
        raise CredentialExpired("Taiga rejected the credentials")
    try:
        data = response.json()
        user_id, name, token = data["id"], data["username"], data["auth_token"]
        if type(user_id) is not int or user_id <= 0 or not isinstance(name, str) or not name:
            raise ValueError
        refresh = data.get("refresh")
        if (
            not isinstance(token, str)
            or not token
            or (refresh is not None and not isinstance(refresh, str))
        ):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise UnexpectedUpstreamResponse("Taiga returned an unexpected session format") from None
    return TaigaLogin(
        user_id, name, TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, token, refresh)
    )
