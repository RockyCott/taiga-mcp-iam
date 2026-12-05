"""MCP tools for issues."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.domain.models import Verbosity
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    WRITE,
    PageSize,
    PositiveInt,
)
from taiga_mcp.schemas.models import (
    MutationFields,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"issues"})
    async def list_issues(
        project_id: PositiveInt,
        page: int = 1,
        page_size: PageSize = 25,
        status_id: int | None = None,
        assignee_id: int | None = None,
        priority_id: int | None = None,
        severity_id: int | None = None,
        issue_type_id: int | None = None,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """List issues with project filters and bounded pagination."""
        params: dict[str, Any] = {"project": project_id}
        for key, value in (
            ("status", status_id),
            ("assigned_to", assignee_id),
            ("priority", priority_id),
            ("severity", severity_id),
            ("type", issue_type_id),
        ):
            if value:
                params[key] = value
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "issues", params=params, page=page, page_size=page_size, verbosity=verbosity
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"issues"})
    async def get_issue(issue_id: PositiveInt, verbosity: Verbosity = Verbosity.STANDARD) -> Any:
        """Get an issue by its internal Taiga ID."""
        return await with_session(
            services, lambda s: services.get_item(s, "issues", issue_id, verbosity)
        )

    @mcp.tool(annotations=WRITE, tags={"issues"})
    async def create_issue(
        project_id: PositiveInt,
        subject: Annotated[str, Field(min_length=1, max_length=500)],
        issue_type_id: PositiveInt,
        priority_id: PositiveInt,
        severity_id: PositiveInt,
        description: Annotated[str, Field(max_length=100_000)] = "",
        assignee_id: int | None = None,
    ) -> Any:
        """Create an issue immediately after confirmation. Resolve valid type, priority, and severity IDs first."""
        payload: dict[str, Any] = {
            "project": project_id,
            "subject": subject,
            "description": description,
            "type": issue_type_id,
            "priority": priority_id,
            "severity": severity_id,
        }
        if assignee_id:
            payload["assigned_to"] = assignee_id
        return await with_session(
            services, lambda s: services.create_item(s, "issues", payload), write=True
        )

    @mcp.tool(annotations=WRITE, tags={"issues"})
    async def update_issue(
        issue_id: PositiveInt, version: Annotated[int, Field(ge=1)], fields: MutationFields
    ) -> Any:
        """Update an issue immediately after confirmation. Use its current Taiga version."""
        return await with_session(
            services,
            lambda s: services.update_item(s, "issues", issue_id, version, fields),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"issues"})
    async def assign_issue(
        issue_id: PositiveInt, assignee_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Assign an issue immediately after confirming the project member and current version."""
        return await with_session(
            services,
            lambda s: services.update_item(
                s, "issues", issue_id, version, {"assigned_to": assignee_id}
            ),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"issues"})
    async def change_issue_status(
        issue_id: PositiveInt, status_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Change an issue status immediately after confirming a valid project status and the current version."""
        return await with_session(
            services,
            lambda s: services.update_item(s, "issues", issue_id, version, {"status": status_id}),
            write=True,
        )

    @mcp.tool(annotations=READ_ONLY, tags={"issues", "identity"})
    async def get_my_issues(page: int = 1, page_size: PageSize = 50) -> Any:
        """List issues assigned to the Taiga account associated with the current session."""
        return await with_session(
            services,
            lambda s: services.list_items(
                s,
                "issues",
                params={"assigned_to": s.account.taiga_user_id},
                page=page,
                page_size=page_size,
            ),
        )
