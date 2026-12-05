"""Registration for the Taiga MCP tool catalog."""

from fastmcp import FastMCP

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.presentation.mcp.tools import (
    discovery,
    drafting,
    epics,
    identity,
    issues,
    projects,
    sprints,
    stories,
    tasks,
    users,
    workflows,
)


def register_tools(mcp: FastMCP, services: ApplicationServices) -> None:
    """Register the supported tools on a FastMCP server."""

    identity.register(mcp, services)
    projects.register(mcp, services)
    epics.register(mcp, services)
    stories.register(mcp, services)
    tasks.register(mcp, services)
    issues.register(mcp, services)
    sprints.register(mcp, services)
    users.register(mcp, services)
    discovery.register(mcp, services)
    workflows.register(mcp, services)
    drafting.register(mcp)
