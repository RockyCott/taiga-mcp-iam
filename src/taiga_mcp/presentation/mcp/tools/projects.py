"""MCP tools for projects."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.domain.models import Verbosity
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    NonEmpty,
    PageSize,
    PositiveInt,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"projects"})
    async def list_projects(
        page: int = 1, page_size: PageSize = 25, verbosity: Verbosity = Verbosity.STANDARD
    ) -> Any:
        """List projects visible to the current Taiga account with pagination."""

        return await with_session(
            services,
            lambda s: services.list_items(
                s, "projects", page=page, page_size=page_size, verbosity=verbosity
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"projects"})
    async def get_project(
        project_id: PositiveInt, verbosity: Verbosity = Verbosity.STANDARD
    ) -> Any:
        """Get a project by its internal numeric Taiga ID."""

        return await with_session(
            services, lambda s: services.get_item(s, "projects", project_id, verbosity)
        )

    @mcp.tool(annotations=READ_ONLY, tags={"projects"})
    async def get_project_by_slug(slug: NonEmpty, verbosity: Verbosity = Verbosity.STANDARD) -> Any:
        """Look up a project by slug to obtain its internal Taiga ID."""

        async def call(s: RequestSession) -> Any:
            raw = await s.taiga.get_json("/projects/by_slug", params={"slug": slug})
            from taiga_mcp.infrastructure.taiga.mappers import map_item

            return map_item(
                raw,
                resource="projects",
                web_base_url=str(services.settings.taiga_web_url),
                verbosity=verbosity,
            )

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"projects"})
    async def get_project_summary(project_id: PositiveInt) -> dict[str, Any]:
        """Return project statistics reported by Taiga."""

        return await with_session(
            services, lambda s: s.taiga.get_json(f"/projects/{project_id}/stats")
        )

    @mcp.tool(annotations=READ_ONLY, tags={"projects", "discovery"})
    async def get_project_configuration(project_id: PositiveInt) -> dict[str, Any]:
        """Discover enabled modules and valid project values before filtering or writing."""

        async def call(s: RequestSession) -> dict[str, Any]:
            endpoints = {
                "modules": f"/projects/{project_id}/modules",
                "user_story_statuses": "/userstory-statuses",
                "task_statuses": "/task-statuses",
                "issue_statuses": "/issue-statuses",
                "epic_statuses": "/epic-statuses",
                "points": "/points",
                "priorities": "/priorities",
                "severities": "/severities",
                "issue_types": "/issue-types",
            }
            result: dict[str, Any] = {}
            for name, path in endpoints.items():
                if name == "modules":
                    result[name] = await s.taiga.get_json(path)
                else:
                    values, _, _ = await s.taiga.list_json(
                        path, params={"project": project_id}, page_size=100
                    )
                    result[name] = values
            return result

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"projects", "backlog"})
    async def get_project_backlog(
        project_id: PositiveInt,
        page: int = 1,
        page_size: PageSize = 50,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """List backlog stories that are outside a sprint, with bounded pagination."""

        return await with_session(
            services,
            lambda s: services.list_items(
                s,
                "userstories",
                params={"project": project_id, "milestone__isnull": "true"},
                page=page,
                page_size=page_size,
                verbosity=verbosity,
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"projects", "discovery"})
    async def get_project_statuses(project_id: PositiveInt) -> dict[str, Any]:
        """List the valid epic, story, task, and issue statuses for a project."""

        config = await get_project_configuration(project_id)
        return {key: value for key, value in config.items() if "statuses" in key}
