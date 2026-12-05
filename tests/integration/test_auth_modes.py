from __future__ import annotations

from secrets import token_urlsafe

import httpx
import pytest
import respx

from taiga_mcp.bootstrap import build_container
from taiga_mcp.config.settings import Settings
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.presentation.mcp.server import create_mcp_server

UPSTREAM = "https://taiga.example/api/v1"


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["taiga", "local"])
async def test_keycloak_free_modes_use_the_expected_taiga_credential(
    settings: Settings, database: Database, mode: str
) -> None:
    personal_token = token_urlsafe()
    password = token_urlsafe()
    upstream_token = token_urlsafe()
    local = mode == "local"
    configuration = Settings.model_validate(
        settings.model_dump()
        | {
            "auth_provider": mode,
            "auth_required": True,
            "public_base_url": "http://localhost:8000",
            "local_username": "operator",
            "local_password": password,
            "local_mcp_token": personal_token,
        }
    )
    container = build_container(configuration)
    mcp = create_mcp_server(container.services, container.auth)
    http_app = mcp.http_app(path="/mcp", stateless_http=True, json_response=True)
    auth = f"Bearer {upstream_token}"
    try:
        with respx.mock:
            login = respx.post(f"{UPSTREAM}/auth").respond(
                200, json={"id": 17, "username": "operator", "auth_token": upstream_token}
            )
            lookup = respx.get(f"{UPSTREAM}/users/me", headers={"Authorization": auth}).respond(
                200, json={"id": 17, "username": "operator"}
            )
            rejected = respx.get(
                f"{UPSTREAM}/users/me", headers={"Authorization": "Bearer invalid"}
            ).respond(401)
            projects = respx.get(f"{UPSTREAM}/projects", headers={"Authorization": auth}).respond(
                200, json=[{"id": 3, "name": "Sandbox"}]
            )
            respx.get(
                f"{UPSTREAM}/epics/25/related_userstories", headers={"Authorization": auth}
            ).respond(200, json=[{"epic": 25, "user_story": 99, "order": 1}])
            async with (
                http_app.lifespan(http_app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=http_app),
                    base_url="http://localhost:8000",
                    headers={"Accept": "application/json, text/event-stream"},
                ) as client,
            ):

                def use_tool(name: str, **arguments: int) -> dict[str, object]:
                    return {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": arguments},
                    }

                assert (
                    await client.post("/mcp", json=use_tool("list_projects"))
                ).status_code == 401
                invalid = await client.post(
                    "/mcp",
                    json=use_tool("list_projects"),
                    headers={"Authorization": "Bearer invalid"},
                )
                assert invalid.status_code == 401
                headers = {"Authorization": f"Bearer {personal_token if local else upstream_token}"}
                for _ in range(2):
                    response = await client.post(
                        "/mcp", headers=headers, json=use_tool("list_projects")
                    )
                    assert response.status_code == 200
                    assert "Sandbox" in response.text
                    assert upstream_token not in response.text and password not in response.text
                status = await client.post(
                    "/mcp",
                    headers=headers,
                    json=use_tool("get_taiga_connection_status"),
                )
                assert status.json()["result"]["structuredContent"]["connected"] is True
                related = await client.post(
                    "/mcp", headers=headers, json=use_tool("get_epic_user_stories", epic_id=25)
                )
                assert related.json()["result"]["structuredContent"]["items"] == [
                    {"epic": 25, "user_story": 99, "order": 1}
                ]
            assert projects.call_count == 2
            assert login.call_count == (1 if local else 0)
            assert lookup.call_count == (0 if local else 4)
            assert rejected.call_count == (0 if local else 1)
    finally:
        await container.close()
