"""Authenticated, bounded MCP resources."""

from __future__ import annotations

import json
from typing import Any

import yaml
from fastmcp import FastMCP

from taiga_mcp.application.prompt_registry import prompt_registry
from taiga_mcp.application.services import ApplicationServices, RequestSession
from taiga_mcp.presentation.mcp.session import with_session


def register_resources(mcp: FastMCP, services: ApplicationServices) -> None:
    @mcp.resource(
        "agile://templates/catalog",
        name="Agile template catalog",
        description="Versioned metadata for read-only prompts and templates.",
        mime_type="application/yaml",
    )
    def agile_template_catalog() -> str:
        return yaml.safe_dump(
            {"prompts": prompt_registry.list()},
            allow_unicode=True,
            sort_keys=False,
        )

    @mcp.resource("agile://standards/user-stories", mime_type="text/markdown")
    def user_story_standards() -> str:
        return """# User story standard
Write an action-oriented title and an As / I want to / so that narrative. Include confirmed
context, measurable acceptance criteria, dependencies, and a definition of done.
Prefer independently testable stories. Ask about missing facts and use confirmed links.
"""

    @mcp.resource("agile://standards/definition-of-ready", mime_type="text/markdown")
    def definition_of_ready() -> str:
        return """# Definition of ready
- The intended user and business value are clear.
- Scope and exclusions are explicit.
- Acceptance criteria are testable.
- Dependencies and open questions are visible.
- The team can estimate the item using its own process.
"""

    @mcp.resource("agile://standards/definition-of-done", mime_type="text/markdown")
    def definition_of_done() -> str:
        return """# Definition of done
- Verify acceptance criteria with evidence.
- Complete required tests and update relevant documentation.
- Complete applicable security, accessibility, observability, and deployment checks.
- Review and integrate the change using the team's process.
"""

    @mcp.resource("agile://standards/naming", mime_type="text/markdown")
    def naming_conventions() -> str:
        return """# Naming conventions
Stories: action verb + functional capability + business context.
Issues: observed behavior + context. Report causes once verified.
Technical tasks: concrete result + affected component.
"""

    @mcp.resource("taiga://capabilities", mime_type="application/json")
    def capability_catalog() -> str:
        return json.dumps(
            {
                "transport": "Streamable HTTP",
                "authentication": services.settings.auth_provider,
                "writes": "Multi-step writes require browser approval",
                "unsupported_by_default": [
                    "project deletion",
                    "membership administration",
                    "permission administration",
                    "unrestricted HTTP requests to Taiga",
                ],
            },
            indent=2,
        )

    @mcp.resource(
        "taiga://projects/{project_id}/metadata",
        name="Project metadata",
        description="Valid configuration values for the authenticated project.",
        mime_type="application/json",
    )
    async def project_metadata(project_id: int) -> str:
        async def call(s: RequestSession) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for resource in (
                "userstory-statuses",
                "task-statuses",
                "issue-statuses",
                "epic-statuses",
                "points",
                "priorities",
                "severities",
                "issue-types",
            ):
                rows, _, _ = await s.taiga.list_json(
                    f"/{resource}", params={"project": project_id}, page_size=100
                )
                result[resource] = rows
            return result

        return json.dumps(await with_session(services, call), default=str)
