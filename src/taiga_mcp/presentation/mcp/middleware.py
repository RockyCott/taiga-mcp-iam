"""Cross-cutting MCP audit and structured-log middleware."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import structlog
from fastmcp.server.middleware import Middleware

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.infrastructure.persistence.repositories import Repository
from taiga_mcp.presentation.mcp.session import current_actor


class AuditMiddleware(Middleware):
    """Record tool outcomes without arguments, content, credentials, or response bodies."""

    def __init__(self, services: ApplicationServices) -> None:
        self.services = services

    async def on_call_tool(self, context: Any, call_next: Any) -> Any:
        tool_name = str(context.message.name)
        correlation_id = str(context.fastmcp_context.request_id or uuid4())
        actor = current_actor(self.services)
        write_prefixes = ("create_", "update_", "assign_", "change_", "add_", "execute_")
        operation = "write" if tool_name.startswith(write_prefixes) else "read"
        outcome = "success"
        error_category: str | None = None
        try:
            result = await call_next(context)
            return result
        except Exception as exc:
            outcome = "failure"
            error_category = type(exc).__name__
            raise
        finally:
            async with self.services.database.session() as db_session:
                repo = Repository(db_session, self.services.cipher)
                identity = await repo.upsert_identity(actor)
                await repo.audit(
                    actor_id=identity.id,
                    client_id=actor.client_id,
                    tool_name=tool_name,
                    operation=operation,
                    correlation_id=correlation_id,
                    outcome=outcome,
                    detail={"error_category": error_category} if error_category else None,
                )
            structlog.get_logger().info(
                "mcp_tool_call",
                correlation_id=correlation_id,
                actor_id=str(identity.id),
                client_id=actor.client_id,
                tool_name=tool_name,
                operation=operation,
                outcome=outcome,
                error_category=error_category,
            )
