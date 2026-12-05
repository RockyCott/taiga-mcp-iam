"""MCP tools for workflows."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.domain.exceptions import InputValidationError
from taiga_mcp.presentation.mcp.session import with_session
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    WRITE,
    PageSize,
    PositiveInt,
)
from taiga_mcp.schemas.models import (
    BugWorkflowInput,
    EpicWorkflowInput,
    RequirementBreakdownInput,
    SprintPlanWorkflowInput,
    StoryWorkflowInput,
)


def register(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.tool(annotations=WRITE, tags={"workflows", "epics"})
    async def create_epic_with_user_stories(
        request: EpicWorkflowInput, dry_run: bool = True
    ) -> Any:
        """Preview an epic and its stories. A dry run does not persist a plan. A saved plan needs browser approval and a separate execution call."""
        return await with_session(
            services,
            lambda s: services.preview_workflow(
                s, "create_epic_with_user_stories", request, dry_run=dry_run
            ),
            write=not dry_run,
        )

    @mcp.tool(annotations=WRITE, tags={"workflows", "stories", "tasks"})
    async def create_user_story_with_tasks(
        request: StoryWorkflowInput, dry_run: bool = True
    ) -> Any:
        """Preview a story and its tasks. Save and approve the plan in the browser before executing it."""
        return await with_session(
            services,
            lambda s: services.preview_workflow(
                s, "create_user_story_with_tasks", request, dry_run=dry_run
            ),
            write=not dry_run,
        )

    @mcp.tool(annotations=WRITE, tags={"workflows", "qa", "issues"})
    async def create_bug_with_reproduction_steps(
        request: BugWorkflowInput, dry_run: bool = True
    ) -> Any:
        """Preview an issue with reproduction steps. Save and approve the plan in the browser before executing it."""
        return await with_session(
            services,
            lambda s: services.preview_workflow(
                s, "create_bug_with_reproduction_steps", request, dry_run=dry_run
            ),
            write=not dry_run,
        )

    @mcp.tool(annotations=WRITE, tags={"workflows", "sprints"})
    async def plan_sprint_from_backlog(
        request: SprintPlanWorkflowInput, dry_run: bool = True
    ) -> Any:
        """Validate selected stories and preview moving them to a sprint. Approve the plan in the browser before executing it."""

        async def call(s: RequestSession) -> Any:
            sprint = await s.taiga.get_json(f"/milestones/{request.sprint_id}")
            if sprint.get("project") != request.project_id:
                raise InputValidationError("El sprint no pertenece al proyecto solicitado")
            stories = []
            conflicts = []
            for story_id in request.user_story_ids:
                story = await s.taiga.get_json(f"/userstories/{story_id}")
                if story.get("project") != request.project_id:
                    raise InputValidationError(f"Story {story_id} does not belong to this project")
                if story.get("milestone") and story.get("milestone") != request.sprint_id:
                    conflicts.append(
                        {
                            "user_story_id": story_id,
                            "current_sprint_id": story.get("milestone"),
                        }
                    )
                stories.append(
                    {
                        "id": story_id,
                        "ref": story.get("ref"),
                        "subject": story.get("subject"),
                        "status": story.get("status"),
                        "assigned_to": story.get("assigned_to"),
                        "total_points": story.get("total_points"),
                    }
                )
            preview = await services.preview_workflow(
                s, "plan_sprint_from_backlog", request, dry_run=dry_run
            )
            rendered = preview.model_dump(mode="json")
            rendered["facts"] = {"sprint": sprint, "stories": stories}
            rendered["scheduling_conflicts"] = conflicts
            rendered["capacity_assessment"] = "No capacity was supplied."
            return rendered

        return await with_session(services, call, write=not dry_run)

    @mcp.tool(annotations=WRITE, tags={"workflows"})
    async def execute_workflow_plan(plan_id: UUID) -> Any:
        """Execute a saved workflow plan once after browser approval. Provide its plan ID."""
        return await with_session(
            services, lambda s: services.execute_workflow(s, plan_id), write=True
        )

    @mcp.tool(annotations=READ_ONLY, tags={"workflows", "reports"})
    async def generate_project_progress_report(project_id: PositiveInt) -> dict[str, Any]:
        """Summarize project data with bounded reads. Label any inferences and cite the available evidence."""

        async def call(s: RequestSession) -> dict[str, Any]:
            project = await s.taiga.get_json(f"/projects/{project_id}")
            stats = await s.taiga.get_json(f"/projects/{project_id}/stats")
            issues, issue_total, _ = await s.taiga.list_json(
                "/issues",
                params={"project": project_id, "status__is_closed": "false"},
                page_size=100,
            )
            blocked: list[dict[str, Any]] = []
            for resource in ("userstories", "tasks"):
                rows, _, _ = await s.taiga.list_json(
                    f"/{resource}",
                    params={"project": project_id, "is_blocked": "true"},
                    page_size=100,
                )
                blocked.extend({"type": resource, **row} for row in rows)
            return {
                "facts": {
                    "project": project,
                    "taiga_stats": stats,
                    "open_issues": issues,
                    "open_issue_total": issue_total,
                    "blocked_items": blocked,
                },
                "observations": [{"kind": "inference", "text": "Blocked items require review."}]
                if blocked
                else [],
            }

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"workflows", "refinement"})
    async def prepare_backlog_refinement(
        project_id: PositiveInt, user_story_ids: list[PositiveInt]
    ) -> dict[str, Any]:
        """Review selected stories for missing information and suggest refinements without changing Taiga."""
        if len(user_story_ids) > services.settings.max_workflow_items:
            raise ToolError("invalid_input: Too many stories for one refinement request")

        async def call(s: RequestSession) -> dict[str, Any]:
            reviews = []
            seen: dict[str, int] = {}
            for item_id in user_story_ids:
                story = await s.taiga.get_json(f"/userstories/{item_id}")
                missing = []
                description = str(story.get("description") or "")
                if not description.strip():
                    missing.append("description")
                if (
                    "acceptance" not in description.casefold()
                    and "aceptación" not in description.casefold()
                    and "given" not in description.casefold()
                ):
                    missing.append("explicit acceptance criteria")
                if not (story.get("assigned_to") or story.get("assigned_users")):
                    missing.append("assignment")
                if not story.get("total_points"):
                    missing.append("estimate")
                normalized = " ".join(str(story.get("subject", "")).casefold().split())
                duplicate_of = seen.get(normalized)
                seen.setdefault(normalized, item_id)
                reviews.append(
                    {
                        "id": item_id,
                        "ref": story.get("ref"),
                        "missing": missing,
                        "possible_duplicate_of": duplicate_of,
                    }
                )
            return {"reviews": reviews, "mutated": False}

        return await with_session(services, call)

    @mcp.tool(annotations=READ_ONLY, tags={"workflows", "planning"})
    async def break_down_requirement(request: RequirementBreakdownInput) -> dict[str, Any]:
        """Break a requirement into proposed outcomes and implementation tasks. Surface any missing information."""

        title = request.requirement.strip().splitlines()[0][:500]
        stories = [
            {
                "title": outcome,
                "user_story": {
                    "role": "missing_information",
                    "functionality": outcome,
                    "business_value": "missing_information",
                },
                "acceptance_criteria": ["missing_information"],
                "dependencies": [],
            }
            for outcome in request.known_outcomes
        ]
        technical_tasks = [
            {
                "area": area,
                "objective": "Define the verified technical change for this area",
                "validation": "missing_information",
            }
            for area in request.technical_areas
        ]
        return {
            "persisted": False,
            "proposal": {
                "epic": {
                    "title": title,
                    "problem_statement": request.requirement,
                    "business_context": request.business_context,
                    "stakeholders": request.stakeholders,
                },
                "user_stories": stories,
                "technical_tasks": technical_tasks,
                "qa_tasks": [
                    {
                        "objective": "Define test cases after confirming the acceptance criteria",
                        "status": "proposed",
                    }
                ],
                "implementation_order": [item["title"] for item in stories],
            },
            "missing_information": [
                "user roles and business value for each outcome",
                "measurable acceptance criteria",
                "dependencies and technical constraints",
            ],
        }

    @mcp.tool(annotations=READ_ONLY, tags={"workflows", "identity"})
    async def get_my_daily_work_summary(page_size: PageSize = 25) -> dict[str, Any]:
        """Summarize the current user's open assignments and blockers without inventing deadlines or commitments."""

        async def call(s: RequestSession) -> dict[str, Any]:
            result: dict[str, Any] = {"taiga_user_id": s.account.taiga_user_id}
            for resource in ("tasks", "userstories", "issues"):
                assignee_filter = "assigned_users" if resource == "userstories" else "assigned_to"
                rows, total, _ = await s.taiga.list_json(
                    f"/{resource}",
                    params={assignee_filter: s.account.taiga_user_id, "status__is_closed": "false"},
                    page_size=page_size,
                )
                result[resource] = {"items": rows, "total": total}
            result["blocked"] = [
                {"type": kind, **item}
                for kind in ("tasks", "userstories")
                for item in result[kind]["items"]
                if item.get("is_blocked")
            ]
            result["generated_at"] = datetime.now(UTC).isoformat()
            return result

        return await with_session(services, call)
