"""Authentication for native Taiga bearer sessions and the personal HTTP endpoint."""

from __future__ import annotations

import hmac
from hashlib import sha256

import httpx
from fastmcp.server.auth import AccessToken, TokenVerifier

from taiga_mcp.config.settings import Settings
from taiga_mcp.domain.exceptions import TaigaMCPError
from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials
from taiga_mcp.infrastructure.taiga.client import TaigaClient

SCOPES = ["taiga:read", "taiga:write"]


class TaigaSessionVerifier(TokenVerifier):
    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        super().__init__(required_scopes=["taiga:read"])
        self._base_url = str(settings.taiga_base_url)
        self._http = http

    async def verify_token(self, token: str) -> AccessToken | None:
        if not token or not token.isascii() or any(character.isspace() for character in token):
            return None
        client = TaigaClient(
            http=self._http,
            base_url=self._base_url,
            credentials=TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, token),
            correlation_id="taiga-session-verification",
        )
        try:
            user = await client.get_json("/users/me")
        except (TaigaMCPError, httpx.RequestError):
            return None
        user_id = user.get("id")
        username = user.get("username")
        if (
            type(user_id) is not int
            or user_id <= 0
            or not isinstance(username, str)
            or not username
            or user.get("is_active") is False
        ):
            return None
        return AccessToken(
            token=token,
            client_id="taiga-session",
            scopes=SCOPES,
            subject=str(user_id),
            claims={
                "iss": f"taiga:{self._base_url}",
                "sub": str(user_id),
                "preferred_username": username,
            },
        )


class LocalTokenVerifier(TokenVerifier):
    def __init__(self, settings: Settings) -> None:
        super().__init__(required_scopes=["taiga:read"])
        self._digest = sha256(settings.local_mcp_token.get_secret_value().encode()).digest()
        self._username = settings.local_username.strip()
        self._issuer = (
            f"urn:taiga-mcp:local:{sha256(str(settings.taiga_base_url).encode()).hexdigest()}"
        )

    async def verify_token(self, token: str) -> AccessToken | None:
        if not hmac.compare_digest(self._digest, sha256(token.encode()).digest()):
            return None
        return AccessToken(
            token=token,
            client_id="taiga-personal",
            scopes=SCOPES,
            subject=self._username,
            claims={
                "iss": self._issuer,
                "sub": self._username,
                "preferred_username": self._username,
            },
        )
