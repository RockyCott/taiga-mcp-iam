"""MCP tools for identity."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.presentation.mcp.session import current_actor, domain_call, native_session_token
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"identity"})
    async def get_current_user() -> dict[str, Any]:
        """Return the verified identity associated with the current MCP session."""

        actor = current_actor(services)
        return {
            "subject": actor.provider_subject,
            "issuer": actor.provider_issuer,
            "email": actor.email,
            "display_name": actor.display_name,
            "client_id": actor.client_id,
            "scopes": sorted(actor.scopes),
        }

    @mcp.tool(
        annotations=READ_ONLY,
        tags={"identity"},
        description=(
            "Check the caller's Taiga connection before listing projects, "
            "user stories, tasks, or issues. This is a read-only check."
        ),
    )
    async def get_taiga_connection_status() -> dict[str, Any]:
        """Check whether the verified caller can access Taiga."""

        return await domain_call(
            services.account_status(
                current_actor(services), native_token=native_session_token(services)
            )
        )

    @mcp.tool(
        annotations=READ_ONLY,
        tags={"identity"},
        description=(
            "Create a short-lived browser URL for account linking in Keycloak mode. When "
            "get_taiga_connection_status returns connected=false, share the complete "
            "URL with the user. Direct credential entry to that browser form."
        ),
    )
    async def get_account_linking_instructions() -> dict[str, Any]:
        """Return a short-lived browser URL for linking a Taiga account in Keycloak mode. Keep account credentials in that browser form."""

        return await domain_call(services.create_linking_url(current_actor(services)))
