from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.domain.exceptions import (
    AccountLinkRequired,
    InsufficientScope,
    WorkflowPlanInvalid,
    WorkflowPlanReplay,
)
from taiga_mcp.domain.models import (
    ActorIdentity,
    AuthenticationMethod,
    LinkStatus,
    TaigaCredentials,
    WorkflowStatus,
)
from taiga_mcp.domain.policies import require_scope
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.persistence.repositories import Repository
from taiga_mcp.infrastructure.security.crypto import token_hash


async def test_approval_token_is_one_time(
    services: ApplicationServices, database: Database
) -> None:
    token = "one-time-approval"
    async with database.session() as session:
        repo = Repository(session, services.cipher)
        identity = await repo.upsert_identity(ActorIdentity("alice", "issuer"))
        row = await repo.create_workflow_plan(
            actor_id=identity.id,
            workflow_name="create_bug_with_reproduction_steps",
            request_hash=hashlib.sha256(b"request").hexdigest(),
            payload={"project_id": 1},
            approval_hash=token_hash(token),
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        plan_id = row.id

    await services.approve_workflow(plan_id, token)
    with pytest.raises(WorkflowPlanReplay):
        await services.approve_workflow(plan_id, token)


async def test_revoked_account_cannot_open_session(
    services: ApplicationServices, database: Database
) -> None:
    actor = ActorIdentity("alice", "issuer", scopes=frozenset({"taiga:read"}))
    async with database.session() as session:
        repo = Repository(session, services.cipher)
        identity = await repo.upsert_identity(actor)
        await repo.save_account(
            identity.id,
            str(services.settings.taiga_base_url),
            1,
            "alice",
            TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "token"),
        )
        row = await repo.get_account(identity.id, str(services.settings.taiga_base_url))
        assert row is not None and row.status is LinkStatus.ACTIVE
        await repo.revoke_account(identity.id, str(services.settings.taiga_base_url))

    async with database.session() as session:
        repo = Repository(session, services.cipher)
        with pytest.raises(AccountLinkRequired):
            await services.open_session(actor, repo)


def test_read_scope_does_not_authorize_writes() -> None:
    actor = ActorIdentity("alice", "issuer", scopes=frozenset({"taiga:read"}))
    with pytest.raises(InsufficientScope):
        require_scope(actor, "taiga:write")


async def test_execution_rejects_a_plan_with_a_mismatched_hash(
    services: ApplicationServices, database: Database
) -> None:
    actor = ActorIdentity("alice", "issuer", scopes=frozenset({"taiga:read", "taiga:write"}))
    async with database.session() as session:
        repo = Repository(session, services.cipher)
        identity = await repo.upsert_identity(actor)
        await repo.save_account(
            identity.id,
            str(services.settings.taiga_base_url),
            1,
            "alice",
            TaigaCredentials(AuthenticationMethod.APPLICATION_TOKEN, "token"),
        )
        row = await repo.create_workflow_plan(
            actor_id=identity.id,
            workflow_name="create_bug_with_reproduction_steps",
            request_hash="0" * 64,
            payload={"project_id": 1},
            approval_hash=token_hash("approval"),
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        row.status = WorkflowStatus.APPROVED.value
        plan_id = row.id

    async with database.session() as session:
        repo = Repository(session, services.cipher)
        request_session = await services.open_session(actor, repo)
        with pytest.raises(WorkflowPlanInvalid, match="fingerprint"):
            await services.execute_workflow(request_session, plan_id)
