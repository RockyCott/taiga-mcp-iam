"""Actor-scoped MCP authentication and error translation."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import TypeVar

from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_access_token

from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.domain.exceptions import TaigaMCPError, UpstreamUnauthorized
from taiga_mcp.domain.models import ActorIdentity
from taiga_mcp.domain.policies import require_scope
from taiga_mcp.infrastructure.persistence.repositories import Repository

T = TypeVar("T")


def native_session_token(services: ApplicationServices) -> str | None:
    token = get_access_token() if services.settings.auth_provider == "taiga" else None
    return token.token if token is not None else None


def current_actor(services: ApplicationServices) -> ActorIdentity:
    """Build identity only from FastMCP's verified access-token context."""

    token = get_access_token()

    if token is None:
        if services.settings.auth_required:
            raise ToolError("Se requiere un token de acceso autenticado")

        return ActorIdentity(
            provider_subject="local-development",
            provider_issuer="urn:taiga-mcp:local",
            display_name="Local development",
            scopes=frozenset({"taiga:read", "taiga:write"}),
        )

    claims = token.claims or {}

    subject = claims.get("sub")
    issuer = claims.get("iss")

    if not isinstance(subject, str) or not subject:
        raise ToolError("El token verificado no contiene el atributo subject")

    if not isinstance(issuer, str) or not issuer:
        raise ToolError("El token verificado no contiene el atributo issuer")

    return ActorIdentity(
        provider_subject=subject,
        provider_issuer=issuer,
        email=claims.get("email"),
        display_name=(claims.get("name") or claims.get("preferred_username")),
        client_id=token.client_id,
        scopes=frozenset(token.scopes),
    )


async def with_session(
    services: ApplicationServices,
    operation: Callable[[RequestSession], Awaitable[T]],
    *,
    write: bool = False,
) -> T:
    try:
        actor = current_actor(services)
        require_scope(actor, "taiga:write" if write else "taiga:read")
        async with services.database.session() as db_session:
            repo = Repository(db_session, services.cipher)
            session = await services.open_session(
                actor, repo, native_token=native_session_token(services)
            )
            try:
                return await operation(session)
            except UpstreamUnauthorized:
                if services.settings.auth_provider == "local":
                    await services.invalidate_local_login(session.account.credentials)
                raise
    except TaigaMCPError as exc:
        raise ToolError(f"{exc.code}: {exc}") from exc


async def domain_call(operation: Awaitable[T]) -> T:
    """Expose only safe domain errors at the MCP boundary."""

    try:
        return await operation
    except TaigaMCPError as exc:
        raise ToolError(f"{exc.code}: {exc}") from exc
