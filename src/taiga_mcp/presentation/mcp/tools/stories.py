"""MCP tools for stories."""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from taiga_mcp.application.project_members import project_members
from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.application.story_workflow import (
    enforce_story_content_safety,
)
from taiga_mcp.domain.exceptions import InputValidationError
from taiga_mcp.domain.models import Verbosity
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    WRITE,
    PageSize,
    PositiveInt,
)
from taiga_mcp.schemas.models import (
    StoryAssignees,
    StoryComment,
    StoryEstimates,
    StoryMutationFields,
    StoryTag,
)


def points_payload(points: StoryEstimates) -> dict[str, int]:
    by_role = {str(estimate.role_id): estimate.point_id for estimate in points}
    if len(by_role) != len(points):
        raise InputValidationError("Supply one point option per role.")
    return by_role


async def project_assignees(
    session: RequestSession, project_id: int, assignee_ids: StoryAssignees
) -> list[int]:
    if not assignee_ids:
        return []
    members = await project_members(session, project_id)
    active_ids = {member["user_id"] for member in members if member["is_active"] is not False}
    invalid = sorted(set(assignee_ids) - active_ids)
    if invalid:
        raise InputValidationError(
            f"Users without active project membership: {invalid}. Use find_project_member."
        )
    return list(dict.fromkeys(assignee_ids))


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"stories"})
    async def list_user_stories(
        project_id: PositiveInt,
        page: int = 1,
        page_size: PageSize = 25,
        milestone_id: int | None = None,
        epic_id: int | None = None,
        status_id: int | None = None,
        assignee_id: int | None = None,
        tags: list[str] | None = None,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """List stories with Taiga filters and bounded pagination."""

        params: dict[str, Any] = {"project": project_id}
        for key, value in (
            ("milestone", milestone_id),
            ("epic", epic_id),
            ("status", status_id),
            ("assigned_users", assignee_id),
        ):
            if value:
                params[key] = value
        if tags:
            params["tags"] = ",".join(tags)
        return await with_session(
            services,
            lambda s: services.list_items(
                s, "userstories", params=params, page=page, page_size=page_size, verbosity=verbosity
            ),
        )

    @mcp.tool(annotations=READ_ONLY, tags={"stories"})
    async def get_user_story(
        user_story_id: PositiveInt, verbosity: Verbosity = Verbosity.STANDARD
    ) -> Any:
        """Get a story by internal ID. The result also includes its visible project reference."""

        return await with_session(
            services, lambda s: services.get_item(s, "userstories", user_story_id, verbosity)
        )

    @mcp.tool(annotations=READ_ONLY, tags={"stories"})
    async def get_user_story_by_ref(
        project_id: PositiveInt,
        reference: PositiveInt,
        verbosity: Verbosity = Verbosity.STANDARD,
    ) -> Any:
        """Get a story by its visible reference within the specified project."""

        return await with_session(
            services,
            lambda s: services.get_by_ref(s, "userstories", project_id, reference, verbosity),
        )

    @mcp.tool(annotations=WRITE, tags={"stories"})
    async def create_user_story(
        project_id: PositiveInt,
        subject: Annotated[str, Field(min_length=1, max_length=500)],
        description: Annotated[str, Field(max_length=100_000)] = "",
        milestone_id: PositiveInt | None = None,
        assignee_id: PositiveInt | None = None,
        tags: Annotated[list[StoryTag], Field(max_length=20)] | None = None,
        assignee_ids: StoryAssignees | None = None,
        points: StoryEstimates | None = None,
        comment: StoryComment | None = None,
    ) -> Any:
        """Create a story after the user confirms the draft and optional fields.

        Use find_project_member for assignees. For estimates, use computable role IDs and point option
        IDs from get_available_project_values. Omit fields that the user has not confirmed.
        """

        async def create(session: RequestSession) -> Any:
            payload: dict[str, Any] = {
                "project": project_id,
                "subject": subject,
                "description": description,
                "tags": tags or [],
            }
            if milestone_id is not None:
                payload["milestone"] = milestone_id
            if assignee_id is not None:
                payload["assigned_to"] = assignee_id
            if points is not None:
                payload["points"] = points_payload(points)
            if assignee_ids is not None:
                payload["assigned_users"] = await project_assignees(
                    session, project_id, assignee_ids
                )
            if comment is not None:
                payload["comment"] = comment
            return await services.create_item(session, "userstories", payload)

        # Validate before opening a Taiga session so a bad draft gets an actionable error.
        try:
            enforce_story_content_safety(description)
        except InputValidationError as exc:
            raise ToolError(f"{exc.code}: {exc}") from exc
        return await with_session(services, create, write=True)

    @mcp.tool(annotations=WRITE, tags={"stories"})
    async def update_user_story(
        user_story_id: PositiveInt,
        version: Annotated[int, Field(ge=1)],
        fields: StoryMutationFields,
    ) -> Any:
        """Update a story using its internal ID and current version, after confirmation.

        assigned_users replaces the list of assignees, assigned_to sets the primary assignee, and
        points updates estimates by role.
        """

        async def update(session: RequestSession) -> Any:
            payload = fields.taiga_payload()
            if fields.description is not None:
                enforce_story_content_safety(fields.description)
            if fields.points is not None:
                payload["points"] = points_payload(fields.points)
            if fields.assigned_users:
                story = await session.taiga.get_json(f"/userstories/{user_story_id}")
                project_id = story.get("project")
                if type(project_id) is not int or project_id <= 0:
                    raise InputValidationError("Taiga did not return the story's project.")
                payload["assigned_users"] = await project_assignees(
                    session, project_id, fields.assigned_users
                )
            return await services.update_item(
                session, "userstories", user_story_id, version, payload
            )

        return await with_session(services, update, write=True)

    @mcp.tool(annotations=WRITE, tags={"stories"})
    async def assign_user_story(
        user_story_id: PositiveInt, assignee_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Change the primary assignee after confirming the member. Pass their user_id and the current story version."""

        return await with_session(
            services,
            lambda s: services.update_item(
                s, "userstories", user_story_id, version, {"assigned_to": assignee_id}
            ),
            write=True,
        )

    @mcp.tool(annotations=WRITE, tags={"stories"})
    async def change_user_story_status(
        user_story_id: PositiveInt, status_id: PositiveInt, version: Annotated[int, Field(ge=1)]
    ) -> Any:
        """Change a story status immediately after confirming a valid project status and the current version."""

        return await with_session(
            services,
            lambda s: services.update_item(
                s, "userstories", user_story_id, version, {"status": status_id}
            ),
            write=True,
        )

    @mcp.tool(annotations=READ_ONLY, tags={"stories", "tasks"})
    async def get_user_story_tasks(
        user_story_id: PositiveInt, page: int = 1, page_size: PageSize = 50
    ) -> Any:
        """List tasks associated with one story, with bounded pagination."""

        return await with_session(
            services,
            lambda s: services.list_items(
                s, "tasks", params={"user_story": user_story_id}, page=page, page_size=page_size
            ),
        )

    @mcp.tool(annotations=WRITE, tags={"stories", "comments"})
    async def add_user_story_comment(
        user_story_id: PositiveInt,
        version: Annotated[int, Field(ge=1)],
        comment: Annotated[str, Field(min_length=1, max_length=20_000)],
    ) -> Any:
        """Add a comment to a story immediately after confirming its text and the current story version."""

        return await with_session(
            services,
            lambda s: services.update_item(
                s, "userstories", user_story_id, version, {"comment": comment}
            ),
            write=True,
        )
