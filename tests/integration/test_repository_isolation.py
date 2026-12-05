from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from taiga_mcp.domain.models import ActorIdentity, AuthenticationMethod, TaigaCredentials
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.persistence.repositories import Repository
from taiga_mcp.infrastructure.security.crypto import CredentialCipher
from taiga_mcp.infrastructure.taiga.client import TaigaClient


@pytest.mark.integration
async def test_accounts_are_scoped_to_identity(
    database: Database, fernet_key: str, settings: object
) -> None:
    cipher = CredentialCipher(fernet_key)
    async with database.session() as session:
        repo = Repository(session, cipher)
        alice = await repo.upsert_identity(ActorIdentity("alice", "issuer"))
        bob = await repo.upsert_identity(ActorIdentity("bob", "issuer"))
        await repo.save_account(
            alice.id,
            "https://taiga.example/api/v1",
            1,
            "alice-taiga",
            TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "alice-token"),
        )
        await repo.save_account(
            bob.id,
            "https://taiga.example/api/v1",
            2,
            "bob-taiga",
            TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "bob-token"),
        )
        alice_account = await repo.get_account(alice.id, "https://taiga.example/api/v1")
        bob_account = await repo.get_account(bob.id, "https://taiga.example/api/v1")

    assert alice_account is not None and alice_account.credentials.access_token == "alice-token"
    assert bob_account is not None and bob_account.credentials.access_token == "bob-token"
    assert alice_account.link_id != bob_account.link_id


@pytest.mark.integration
async def test_concurrent_clients_never_mix_authorization_headers() -> None:
    observed: dict[str, str] = {}

    def responder(request: httpx.Request) -> httpx.Response:
        observed[request.url.params["actor"]] = request.headers["authorization"]
        return httpx.Response(200, json={"id": 1})

    async with httpx.AsyncClient() as http:
        alice = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "alice-token"),
            correlation_id="alice",
        )
        bob = TaigaClient(
            http=http,
            base_url="https://taiga.example/api/v1",
            credentials=TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "bob-token"),
            correlation_id="bob",
        )
        with respx.mock:
            respx.get("https://taiga.example/api/v1/users/me").mock(side_effect=responder)
            await asyncio.gather(
                alice.get_json("/users/me", params={"actor": "alice"}),
                bob.get_json("/users/me", params={"actor": "bob"}),
            )

    assert observed == {
        "alice": "Application alice-token",
        "bob": "Application bob-token",
    }
