from __future__ import annotations

import httpx
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.presentation.mcp.server import create_mcp_server


async def test_missing_authentication_is_rejected(
    services: ApplicationServices,
) -> None:
    auth = StaticTokenVerifier(tokens={"valid": {"client_id": "test", "scopes": ["taiga:read"]}})
    mcp = create_mcp_server(services, auth=auth)
    mcp_app = mcp.http_app(path="/mcp", stateless_http=True, json_response=True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=mcp_app), base_url="http://testserver"
    ) as client:
        response = await client.post(
            "/mcp",
            headers={"accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
    assert response.status_code == 401
