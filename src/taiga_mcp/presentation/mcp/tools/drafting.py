"""MCP tools for drafting."""

from __future__ import annotations

from typing import Any

from fastmcp import FastMCP

from taiga_mcp.application.prompt_registry import prompt_registry
from taiga_mcp.application.story_workflow import (
    prepare_user_story,
    validate_user_story,
)
from taiga_mcp.presentation.mcp.tools.common import (
    READ_ONLY,
    NonEmpty,
)
from taiga_mcp.schemas.models import (
    UserStoryPreparationInput,
    UserStoryValidationInput,
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "discovery"})
    async def list_available_prompts(
        category: str | None = None,
        entity_type: str | None = None,
        purpose: str | None = None,
    ) -> dict[str, Any]:
        """List prompt metadata with optional filters. This tool reads the local catalog."""

        items = prompt_registry.list(
            category=category,
            entity_type=entity_type,
            purpose=purpose,
        )
        return {"items": items, "count": len(items), "read_only": True}

    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "discovery"})
    async def get_prompt_template(identifier: NonEmpty) -> dict[str, Any]:
        """Get the full template and instructions for a prompt ID."""

        try:
            return prompt_registry.details(identifier)
        except ValueError:
            return {
                "ok": False,
                "error_code": "prompt_not_found",
                "message": f"Unknown template identifier con el identificador '{identifier}'.",
                "read_only": True,
            }

    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "stories"})
    async def get_user_story_template() -> dict[str, Any]:
        """Get the recommended user story template and drafting workflow."""

        return prompt_registry.details("write_user_story")

    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "tasks"})
    async def get_task_template() -> dict[str, Any]:
        """Get the template for actionable, verifiable tasks."""

        return prompt_registry.details("write_technical_task")

    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "issues"})
    async def get_issue_template() -> dict[str, Any]:
        """Get the template for reproducible issues based on observed behavior."""

        return prompt_registry.details("write_bug_report")

    @mcp.tool(annotations=READ_ONLY, tags={"prompts", "workflows"})
    async def get_ai_workflow_guidance() -> dict[str, Any]:
        """Summarize how to discover, draft, validate, confirm, and execute safely."""

        return {
            "steps": [
                {
                    "order": 1,
                    "action": "link",
                    "tools": ["get_taiga_connection_status", "get_account_linking_instructions"],
                    "instruction": "In Keycloak mode, open the linking URL in your browser if account linking is required.",
                },
                {
                    "order": 2,
                    "action": "discover",
                    "tools": [
                        "list_available_prompts",
                        "get_prompt_template",
                        "find_project_member",
                        "get_available_project_values",
                    ],
                },
                {
                    "order": 3,
                    "action": "prepare",
                    "tools": ["prepare_user_story", "break_down_requirement"],
                },
                {"order": 4, "action": "validate", "tools": ["validate_user_story"]},
                {
                    "order": 5,
                    "action": "confirm",
                    "instruction": "Show the draft and confirm optional fields with the user.",
                },
                {
                    "order": 6,
                    "action": "mutate",
                    "instruction": "Call a write tool. Multi-step workflows require a plan and browser approval.",
                },
            ],
            "safety": [
                "Ask the user about missing information.",
                "Template, preparation, and validation tools only return information.",
                "Look up project-specific values before passing Taiga IDs.",
            ],
            "read_only": True,
        }

    @mcp.tool(
        name="prepare_user_story",
        annotations=READ_ONLY,
        tags={"stories", "workflows", "drafting"},
        description=(
            "Use confirmed story details, flag missing information, and "
            "suggest questions before producing a draft. Run validation "
            "on the draft before creating the story in Taiga."
        ),
    )
    async def prepare_user_story_public(request: UserStoryPreparationInput) -> dict[str, Any]:
        return prepare_user_story(request)

    @mcp.tool(
        name="validate_user_story",
        annotations=READ_ONLY,
        tags={"stories", "workflows", "validation"},
        description=(
            "Check a story draft against the template for order, required sections, "
            "placeholders, links, images, secrets, and Given/When/Then criteria. "
            "Review meaning with the user before writing to Taiga."
        ),
    )
    async def validate_user_story_public(request: UserStoryValidationInput) -> dict[str, Any]:
        return validate_user_story(request.description, request.subject)
