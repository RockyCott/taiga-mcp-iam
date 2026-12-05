"""Repositories with actor-scoped account and workflow access."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from taiga_mcp.domain.models import (
    ActorIdentity,
    AuthenticationMethod,
    IdentityStatus,
    LinkStatus,
    StoredIdentity,
    TaigaAccount,
    TaigaCredentials,
    WorkflowPlan,
    WorkflowStatus,
)
from taiga_mcp.infrastructure.persistence.models import (
    AuditEventRow,
    LinkChallengeRow,
    TaigaAccountLinkRow,
    UserIdentityRow,
    WorkflowExecutionRow,
)
from taiga_mcp.infrastructure.security.crypto import CredentialCipher


class Repository:
    def __init__(self, session: AsyncSession, cipher: CredentialCipher) -> None:
        self.session = session
        self.cipher = cipher

    async def upsert_identity(self, actor: ActorIdentity) -> StoredIdentity:
        query = select(UserIdentityRow).where(
            UserIdentityRow.provider_issuer == actor.provider_issuer,
            UserIdentityRow.provider_subject == actor.provider_subject,
        )
        row = (await self.session.execute(query)).scalar_one_or_none()
        if row is None:
            row = UserIdentityRow(
                provider_issuer=actor.provider_issuer,
                provider_subject=actor.provider_subject,
                email=actor.email,
                display_name=actor.display_name,
            )
            self.session.add(row)
            await self.session.flush()
        else:
            row.email = actor.email
            row.display_name = actor.display_name
        return StoredIdentity(id=row.id, actor=actor, status=IdentityStatus(row.status))

    async def get_account(self, identity_id: UUID, instance_id: str) -> TaigaAccount | None:
        query = select(TaigaAccountLinkRow).where(
            TaigaAccountLinkRow.user_identity_id == identity_id,
            TaigaAccountLinkRow.taiga_instance_id == instance_id,
        )
        row = (await self.session.execute(query)).scalar_one_or_none()
        if row is None:
            return None
        return TaigaAccount(
            link_id=row.id,
            identity_id=row.user_identity_id,
            taiga_user_id=row.taiga_user_id,
            taiga_username=row.taiga_username,
            credentials=self.cipher.decrypt(row.encrypted_credentials),
            status=LinkStatus(row.status),
        )

    async def save_account(
        self,
        identity_id: UUID,
        instance_id: str,
        taiga_user_id: int,
        taiga_username: str,
        credentials: TaigaCredentials,
    ) -> TaigaAccountLinkRow:
        query = select(TaigaAccountLinkRow).where(
            TaigaAccountLinkRow.user_identity_id == identity_id,
            TaigaAccountLinkRow.taiga_instance_id == instance_id,
        )
        row = (await self.session.execute(query)).scalar_one_or_none()
        encrypted = self.cipher.encrypt(credentials)
        if row is None:
            row = TaigaAccountLinkRow(
                user_identity_id=identity_id,
                taiga_user_id=taiga_user_id,
                taiga_username=taiga_username,
                taiga_instance_id=instance_id,
                authentication_method=credentials.method.value,
                encrypted_credentials=encrypted,
                credentials_expires_at=credentials.expires_at,
                status=LinkStatus.ACTIVE.value,
            )
            self.session.add(row)
        else:
            row.taiga_user_id = taiga_user_id
            row.taiga_username = taiga_username
            row.authentication_method = credentials.method.value
            row.encrypted_credentials = encrypted
            row.credentials_expires_at = credentials.expires_at
            row.status = LinkStatus.ACTIVE.value
        await self.session.flush()
        return row

    async def revoke_account(self, identity_id: UUID, instance_id: str) -> bool:
        query = select(TaigaAccountLinkRow).where(
            TaigaAccountLinkRow.user_identity_id == identity_id,
            TaigaAccountLinkRow.taiga_instance_id == instance_id,
        )
        row = (await self.session.execute(query)).scalar_one_or_none()
        if row is None:
            return False
        row.status = LinkStatus.REVOKED.value
        row.encrypted_credentials = self.cipher.encrypt(
            TaigaCredentials(AuthenticationMethod.BEARER_TOKEN, "revoked")
        )
        return True

    async def create_link_challenge(
        self, identity_id: UUID, token_digest: str, expires_at: datetime
    ) -> LinkChallengeRow:
        row = LinkChallengeRow(
            user_identity_id=identity_id, token_hash=token_digest, expires_at=expires_at
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def get_link_challenge(self, token_digest: str) -> LinkChallengeRow | None:
        query = select(LinkChallengeRow).where(LinkChallengeRow.token_hash == token_digest)
        return (await self.session.execute(query)).scalar_one_or_none()

    async def create_workflow_plan(
        self,
        *,
        actor_id: UUID,
        workflow_name: str,
        request_hash: str,
        payload: dict[str, Any],
        approval_hash: str,
        expires_at: datetime,
    ) -> WorkflowExecutionRow:
        row = WorkflowExecutionRow(
            actor_id=actor_id,
            workflow_name=workflow_name,
            request_hash=request_hash,
            plan_payload=payload,
            approval_token_hash=approval_hash,
            expires_at=expires_at,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def get_workflow_plan(self, actor_id: UUID, plan_id: UUID) -> WorkflowPlan | None:
        query = select(WorkflowExecutionRow).where(
            WorkflowExecutionRow.id == plan_id,
            WorkflowExecutionRow.actor_id == actor_id,
        )
        row = (await self.session.execute(query)).scalar_one_or_none()
        if row is None:
            return None
        return WorkflowPlan(
            id=row.id,
            actor_id=row.actor_id,
            workflow_name=row.workflow_name,
            payload=row.plan_payload,
            status=WorkflowStatus(row.status),
            expires_at=row.expires_at,
        )

    async def get_workflow_row(
        self, plan_id: UUID, *, for_update: bool = False
    ) -> WorkflowExecutionRow | None:
        query = select(WorkflowExecutionRow).where(WorkflowExecutionRow.id == plan_id)
        if for_update:
            query = query.with_for_update()
        return (await self.session.execute(query)).scalar_one_or_none()

    async def audit(
        self,
        *,
        actor_id: UUID | None,
        client_id: str | None,
        tool_name: str | None,
        operation: str,
        correlation_id: str,
        outcome: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.session.add(
            AuditEventRow(
                actor_id=actor_id,
                client_id=client_id,
                tool_name=tool_name,
                operation=operation,
                resource_type=resource_type,
                resource_id=resource_id,
                correlation_id=correlation_id,
                outcome=outcome,
                detail=detail,
            )
        )


def is_expired(value: datetime) -> bool:
    normalized = value if value.tzinfo else value.replace(tzinfo=UTC)
    return normalized <= datetime.now(UTC)
