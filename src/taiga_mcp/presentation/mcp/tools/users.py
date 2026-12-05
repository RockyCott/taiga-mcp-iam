"""MCP tools for users."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from taiga_mcp.application.project_members import normalize_member_query, project_members
from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.domain.exceptions import InputValidationError
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    PageSize,
    PositiveInt,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    async def member_page(project_id: int, page: int, page_size: int) -> dict[str, Any]:
        async def call(session: RequestSession) -> dict[str, Any]:
            members = await project_members(session, project_id)
            size = min(page_size, services.settings.max_page_size)
            offset = (page - 1) * size
            return {
                "items": members[offset : offset + size],
                "page": page,
                "page_size": size,
                "total": len(members),
                "has_next": offset + size < len(members),
            }

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"projects", "members"})
    async def get_project_members(
        project_id: PositiveInt, page: PositiveInt = 1, page_size: PageSize = 50
    ) -> dict[str, Any]:
        """List project memberships. Use user_id to assign work."""

        return await member_page(project_id, page, page_size)

    @mcp.tool(annotations=READ_ONLY, tags={"members"})
    async def list_project_members(
        project_id: PositiveInt, page: PositiveInt = 1, page_size: PageSize = 50
    ) -> dict[str, Any]:
        """List project members with pagination. Use user_id to assign work."""

        return await member_page(project_id, page, page_size)

    @mcp.tool(annotations=READ_ONLY, tags={"members"})
    async def find_project_member(
        project_id: PositiveInt, query: Annotated[str, Field(min_length=1, max_length=200)]
    ) -> dict[str, Any]:
        """Find active project members by name or @username, ignoring case and accents.

        Use user_id for assignments. Ask the user to choose when multiple matches are plausible.
        """

        async def call(session: RequestSession) -> dict[str, Any]:
            term = normalize_member_query(query)
            if not term:
                raise InputValidationError("Provide a name or username to search for.")
            matches = []
            for member in await project_members(session, project_id):
                if member["is_active"] is False or member["user_id"] is None:
                    continue
                username = normalize_member_query(member["username"] or "")
                name = normalize_member_query(member["full_name"] or "")
                if term in username or term in name:
                    rank = 0 if term == username else 1 if term == name else 2
                    matches.append((rank, name, member["user_id"], member))
            matches.sort(key=lambda match: match[:3])
            return {
                "matches": [match[3] for match in matches[:20]],
                "truncated": len(matches) > 20,
                "total_matches": len(matches),
            }

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"identity", "assignments"})
    async def get_my_assignments(page_size: PageSize = 50) -> dict[str, Any]:
        """List open work assigned to the current Taiga account."""

        async def call(s: RequestSession) -> dict[str, Any]:
            result = {}
            for resource in ("userstories", "tasks", "issues"):
                rows, total, _ = await s.taiga.list_json(
                    f"/{resource}",
                    params={
                        "assigned_users"
                        if resource == "userstories"
                        else "assigned_to": s.account.taiga_user_id
                    },
                    page_size=page_size,
                )
                result[resource] = {"items": rows[:page_size], "total": total}
            return result

        return await with_session(services, call)
