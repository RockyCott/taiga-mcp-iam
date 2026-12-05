"""Composition root."""

from __future__ import annotations

from dataclasses import dataclass

import httpx
from fastmcp.server.auth import AuthProvider, RemoteAuthProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier
from pydantic import AnyHttpUrl

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.config.settings import Settings
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.security.auth import LocalTokenVerifier, TaigaSessionVerifier
from taiga_mcp.infrastructure.security.crypto import CredentialCipher


@dataclass(slots=True)
class Container:
    settings: Settings
    database: Database
    cipher: CredentialCipher
    http: httpx.AsyncClient
    auth: AuthProvider | None
    services: ApplicationServices

    async def close(self) -> None:
        await self.http.aclose()
        await self.database.close()


def build_container(settings: Settings) -> Container:
    cipher = CredentialCipher(settings.encryption_keys.get_secret_value())
    database = Database(settings.database_url)
    http = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.request_timeout_seconds),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        follow_redirects=False,
        headers={"User-Agent": "taiga-mcp-server/0.1.0"},
    )
    auth: AuthProvider | None = None
    if settings.auth_provider == "taiga":
        auth = TaigaSessionVerifier(settings, http)
    elif settings.auth_provider == "local":
        auth = LocalTokenVerifier(settings)
    elif settings.auth_required:
        auth = RemoteAuthProvider(
            authorization_servers=[AnyHttpUrl(settings.realm_url)],
            base_url=AnyHttpUrl(settings.public_url()),
            scopes_supported=list(dict.fromkeys([*settings.required_scopes, "taiga:write"])),
            token_verifier=JWTVerifier(
                jwks_uri=settings.jwks_url,
                issuer=settings.realm_url,
                audience=settings.oidc_audience,
                algorithm="RS256",
                required_scopes=settings.required_scopes,
            ),
        )
    services = ApplicationServices(settings=settings, database=database, cipher=cipher, http=http)
    return Container(settings, database, cipher, http, auth, services)
