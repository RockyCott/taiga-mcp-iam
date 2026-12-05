from __future__ import annotations

import httpx
import pytest
import respx

from taiga_mcp.domain.exceptions import UpstreamConflict, UpstreamUnavailable
from taiga_mcp.domain.models import AuthenticationMethod, TaigaCredentials
from taiga_mcp.infrastructure.taiga.client import TaigaClient


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        (AuthenticationMethod.APPLICATION_TOKEN, "Application app-token"),
        (AuthenticationMethod.BEARER_TOKEN, "Bearer app-token"),
    ],
)
async def test_authentication_header_scheme(method: AuthenticationMethod, expected: str) -> None:
    async with httpx.AsyncClient() as http:
        client = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(method, "app-token"),
            correlation_id="correlation",
        )
        with respx.mock(assert_all_called=True) as mock:
            route = mock.get("https://taiga.example/api/v1/users/me").mock(
                return_value=httpx.Response(200, json={"id": 1})
            )
            await client.get_json("/users/me")
            assert route.calls[0].request.headers["authorization"] == expected
            assert route.calls[0].request.headers["x-correlation-id"] == "correlation"


async def test_safe_get_retries_but_write_does_not() -> None:
    async with httpx.AsyncClient() as http:
        client = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, "token"),
            correlation_id="c",
        )
        with respx.mock:
            get_route = respx.get("https://taiga.example/api/v1/projects/1").mock(
                side_effect=[httpx.Response(503), httpx.Response(200, json={"id": 1})]
            )
            assert (await client.get_json("/projects/1"))["id"] == 1
            assert get_route.call_count == 2

            write_route = respx.post("https://taiga.example/api/v1/tasks").mock(
                return_value=httpx.Response(503)
            )
            with pytest.raises(UpstreamUnavailable):
                await client.create("tasks", {"subject": "x"})
            assert write_route.call_count == 1


async def test_version_conflict_is_typed() -> None:
    async with httpx.AsyncClient() as http:
        client = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, "token"),
            correlation_id="c",
        )
        with respx.mock:
            respx.patch("https://taiga.example/api/v1/tasks/3").mock(
                return_value=httpx.Response(400, json={"version": "invalid version"})
            )
            with pytest.raises(UpstreamConflict):
                await client.update("tasks", 3, {"subject": "new"}, version=2)


async def test_path_validation_blocks_arbitrary_urls() -> None:
    async with httpx.AsyncClient() as http:
        client = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, "token"),
            correlation_id="c",
        )
        with pytest.raises(ValueError):
            await client.get_json("https://attacker.example/")


def test_upstream_error_redacts_nested_secrets() -> None:
    response = httpx.Response(
        400,
        json={
            "detail": {"access_token": "sensitive", "reason": "invalid"},
            "password_hint": "sensitive",
        },
    )

    rendered = TaigaClient._safe_error(response)

    assert "sensitive" not in rendered
    assert "[REDACTADO]" in rendered
    assert "invalid" in rendered
