"""Central registration of the supported MCP tool catalog."""

from fastmcp import FastMCP

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.presentation.mcp.tools.discovery import register_discovery_tools
from taiga_mcp.presentation.mcp.tools.epics import register_epic_tools
from taiga_mcp.presentation.mcp.tools.identity import register_identity_tools
from taiga_mcp.presentation.mcp.tools.issues import register_issue_tools
from taiga_mcp.presentation.mcp.tools.projects import register_project_tools
from taiga_mcp.presentation.mcp.tools.prompts import register_prompt_tools
from taiga_mcp.presentation.mcp.tools.refinement import register_refinement_tools
from taiga_mcp.presentation.mcp.tools.reports import register_report_tools
from taiga_mcp.presentation.mcp.tools.sprints import register_sprint_tools
from taiga_mcp.presentation.mcp.tools.tasks import register_task_tools
from taiga_mcp.presentation.mcp.tools.user_stories import register_user_story_tools
from taiga_mcp.presentation.mcp.tools.workflows import register_workflow_tools


def register_tools(mcp: FastMCP, services: ApplicationServices) -> None:
    """Register all supported tools by functional domain."""

    register_identity_tools(mcp, services)
    register_project_tools(mcp, services)
    register_epic_tools(mcp, services)
    register_user_story_tools(mcp, services)
    register_task_tools(mcp, services)
    register_issue_tools(mcp, services)
    register_sprint_tools(mcp, services)
    register_discovery_tools(mcp, services)
    register_workflow_tools(mcp, services)
    register_report_tools(mcp, services)
    register_refinement_tools(mcp, services)
    register_prompt_tools(mcp)
