# Architecture

FastMCP serves Streamable HTTP at `/mcp`. FastAPI provides readiness, account
linking and browser approval routes. MCP tools are grouped by Taiga domain under
`presentation/mcp/tools`. The shared prompt registry lives in `application`.

The authentication layer verifies requests before tools can acquire an
application session. The session resolves the current Taiga account and applies
its upstream permissions. The Taiga adapter validates response shapes, caps
pagination, and redacts common credential fields in upstream errors.

PostgreSQL persists linked identities, encrypted Taiga credentials, workflow
plans, and audit records. Browser linking and approval links expire. An approved
workflow is bound to its actor and stored payload and can be executed once.
