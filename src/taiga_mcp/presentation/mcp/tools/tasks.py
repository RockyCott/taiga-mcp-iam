"""MCP tools for tasks."""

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
    @mcp.tool(annotations=READ_ONLY, tags={"tasks"})
    async def list_tasks(
        project_id: PositiveInt,
        page: int = 1,
        page_size: PageSize = 25,
        user_story_id: int | None = None,
        status_id: int | None = None,
        assignee_id: int | None = None,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """List tasks by project, story, status, or assignee."""
        params: dict[str, Any] = {"project": project_id}
        for key, value in (
            ("user_story", user_story_id),
            ("status", status_id),
            ("assigned_to", assignee_id),
        ):
            if value:
                params[key] = value
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "tasks", params=params, page=page, page_size=page_size, verbosity=verbosity
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"tasks"})
    async def get_task(task_id: PositiveInt, verbosity: Verbosity = Verbosity.STANDARD) -> Any:
        """Get a task by its internal Taiga ID."""
        return await with_session(
            services, lambda s: services.get_item(s, "tasks", task_id, verbosity)
        )

    @mcp.tool(annotations=WRITE, tags={"tasks"})
    async def create_task(
        project_id: PositiveInt,
        user_story_id: PositiveInt,
        subject: Annotated[str, Field(min_length=1, max_length=500)],
        description: Annotated[str, Field(max_length=100_000)] = "",
        assignee_id: int | None = None,
    ) -> Any:
        """Create a task immediately after the user confirms its objective, parent story, and text."""
        payload: dict[str, Any] = {
            "project": project_id,
            "user_story": user_story_id,
            "subject": subject,
            "description": description,
        }
        if assignee_id:
            payload["assigned_to"] = assignee_id
        return await with_session(
            services, lambda s: services.create_item(s, "tasks", payload), write=True
        )

    @mcp.tool(annotations=WRITE, tags={"tasks"})
    async def update_task(
        task_id: PositiveInt, version: Annotated[int, Field(ge=1)], fields: MutationFields
    ) -> Any:
        """Update a task immediately after confirmation. Use its current Taiga version."""
        return await with_session(
            services,
            lambda s: services.update_item(s, "tasks", task_id, version, fields),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"tasks"})
    async def assign_task(
        task_id: PositiveInt, assignee_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Assign a task immediately after confirming the project member and current version."""
        return await with_session(
            services,
            lambda s: services.update_item(
                s, "tasks", task_id, version, {"assigned_to": assignee_id}
            ),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"tasks"})
    async def change_task_status(
        task_id: PositiveInt, status_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Change a task status immediately after confirming a valid project status and the current version."""
        return await with_session(
            services,
            lambda s: services.update_item(s, "tasks", task_id, version, {"status": status_id}),
            write=True,
        )

    @mcp.tool(annotations=READ_ONLY, tags={"tasks", "identity"})
    async def get_my_tasks(page: int = 1, page_size: PageSize = 50) -> Any:
        """List tasks assigned to the Taiga account associated with the current session."""
        return await with_session(
            services,
            lambda s: services.list_items(
                s,
                "tasks",
                params={"assigned_to": s.account.taiga_user_id},
                page=page,
                page_size=page_size,
            ),
        )

    @mcp.tool(annotations=WRITE, tags={"tasks", "comments"})
    async def add_task_comment(
        task_id: PositiveInt,
        version: Annotated[int, Field(ge=1)],
        comment: Annotated[str, Field(min_length=1, max_length=20_000)],
    ) -> Any:
        """Add a comment to a task immediately after confirming the text and current version."""
        return await with_session(
            services,
            lambda s: services.update_item(s, "tasks", task_id, version, {"comment": comment}),
            write=True,
        )
