"""MCP tools for epics."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from taiga_mcp.application.services import ApplicationServices, RequestSession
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
    @mcp.tool(annotations=READ_ONLY, tags={"epics"})
    async def list_epics(
        project_id: PositiveInt,
        page: int = 1,
        page_size: PageSize = 25,
        status_id: int | None = None,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """List project epics with filters and bounded pagination."""

        params: dict[str, Any] = {"project": project_id}
        if status_id:
            params["status"] = status_id
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "epics", params=params, page=page, page_size=page_size, verbosity=verbosity
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"epics"})
    async def get_epic(epic_id: PositiveInt, verbosity: Verbosity = Verbosity.STANDARD) -> Any:
        """Get an epic by its internal Taiga ID."""

        return await with_session(
            services, lambda s: services.get_item(s, "epics", epic_id, verbosity)
        )

    @mcp.tool(annotations=WRITE, tags={"epics"})
    async def create_epic(
        project_id: PositiveInt,
        subject: Annotated[str, Field(min_length=1, max_length=500)],
        description: Annotated[str, Field(max_length=100_000)] = "",
        tags: list[str] | None = None,
    ) -> Any:
        """Create an epic immediately after user confirmation. Use the approved workflow to create an epic with several stories."""

        return await with_session(
            services,
            lambda s: services.create_item(
                s,
                "epics",
                {
                    "project": project_id,
                    "subject": subject,
                    "description": description,
                    "tags": tags or [],
                },
            ),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"epics"})
    async def update_epic(
        epic_id: PositiveInt, version: Annotated[int, Field(ge=1)], fields: MutationFields
    ) -> Any:
        """Update an epic immediately after confirmation. Use its current Taiga version."""

        return await with_session(
            services,
            lambda s: services.update_item(s, "epics", epic_id, version, fields),
            write=True,
        )

    @mcp.tool(annotations=READ_ONLY, tags={"epics", "stories"})
    async def get_epic_user_stories(
        epic_id: PositiveInt, page: int = 1, page_size: PageSize = 50
    ) -> Any:
        """List existing links between an epic and its user stories."""

        async def related(session: RequestSession) -> dict[str, Any]:
            size = min(page_size, services.settings.max_page_size)
            items, total, has_next = await session.taiga.list_json(
                f"/epics/{epic_id}/related_userstories", page=page, page_size=size
            )
            return {
                "items": items,
                "page": page,
                "page_size": size,
                "total": total,
                "has_next": has_next,
            }

        return await with_session(services, related)

    @mcp.tool(annotations=WRITE, tags={"epics", "stories"})
    async def link_user_story_to_epic(epic_id: PositiveInt, user_story_id: PositiveInt) -> Any:
        """Link an existing user story to an epic after confirmation.

        Use both internal IDs. Resolve a story #ref with get_user_story_by_ref and the corresponding project.
        """

        return await with_session(
            services,
            lambda s: services.link_user_story_to_epic(s, epic_id, user_story_id),
            write=True,
        )
