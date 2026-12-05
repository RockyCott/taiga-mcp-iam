"""MCP tools for sprints."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    WRITE,
    PageSize,
    PositiveInt,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"sprints"})
    async def list_sprints(project_id: PositiveInt, page: int = 1, page_size: PageSize = 25) -> Any:
        """List project milestones or sprints with pagination."""
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "milestones", params={"project": project_id}, page=page, page_size=page_size
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"sprints"})
    async def get_sprint(sprint_id: PositiveInt) -> Any:
        """Get a sprint or milestone by internal ID."""
        return await with_session(services, lambda s: services.get_item(s, "milestones", sprint_id))

    @mcp.tool(annotations=READ_ONLY, tags={"sprints"})
    async def get_active_sprint(project_id: PositiveInt) -> dict[str, Any]:
        """Find active sprints using inclusive dates and report any overlap."""

        async def call(s: RequestSession) -> dict[str, Any]:
            rows, _, _ = await s.taiga.list_json(
                "/milestones", params={"project": project_id, "closed": "false"}, page_size=100
            )
            today = date.today()
            active = []
            undated = []
            for row in rows:
                start, finish = row.get("estimated_start"), row.get("estimated_finish")
                if not start or not finish:
                    undated.append(row)
                elif date.fromisoformat(start) <= today <= date.fromisoformat(finish):
                    active.append(row)
            return {
                "policy": "open milestone whose start date <= today <= end date",
                "active": active,
                "overlap": len(active) > 1,
                "undated_open_sprints": undated,
            }

        return await with_session(services, call)

    @mcp.tool(annotations=WRITE, tags={"sprints"})
    async def create_sprint(
        project_id: PositiveInt,
        name: Annotated[str, Field(min_length=1, max_length=250)],
        estimated_start: date,
        estimated_finish: date,
    ) -> Any:
        """Create a sprint immediately after validating the dates and obtaining confirmation."""
        if estimated_finish < estimated_start:
            raise ToolError("invalid_input: estimated_finish cannot precede estimated_start")
        payload = {
            "project": project_id,
            "name": name,
            "estimated_start": estimated_start.isoformat(),
            "estimated_finish": estimated_finish.isoformat(),
        }
        return await with_session(
            services, lambda s: services.create_item(s, "milestones", payload), write=True
        )

    @mcp.tool(annotations=READ_ONLY, tags={"sprints", "stories"})
    async def get_sprint_user_stories(
        sprint_id: PositiveInt, page: int = 1, page_size: PageSize = 50
    ) -> Any:
        """List stories assigned to a sprint, with bounded pagination."""
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "userstories", params={"milestone": sprint_id}, page=page, page_size=page_size
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"sprints", "tasks"})
    async def get_sprint_tasks(
        sprint_id: PositiveInt, page: int = 1, page_size: PageSize = 50
    ) -> Any:
        """List tasks on stories in a sprint using the Taiga milestone filter."""
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "tasks", params={"milestone": sprint_id}, page=page, page_size=page_size
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"sprints", "reports"})
    async def get_sprint_progress(sprint_id: PositiveInt) -> dict[str, Any]:
        """Return sprint statistics reported by Taiga. Use them as evidence when discussing velocity or capacity."""
        return await with_session(
            services, lambda s: s.taiga.get_json(f"/milestones/{sprint_id}/stats")
        )
