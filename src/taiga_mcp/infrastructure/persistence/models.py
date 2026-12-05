"""Relational persistence models; Taiga work items are intentionally absent."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class UserIdentityRow(TimestampMixin, Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("provider_issuer", "provider_subject", name="uq_identity_issuer_subject"),
        Index("ix_identity_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_issuer: Mapped[str] = mapped_column(String(2048), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    account_links: Mapped[list[TaigaAccountLinkRow]] = relationship(
        back_populates="identity", cascade="all, delete-orphan"
    )


class TaigaAccountLinkRow(TimestampMixin, Base):
    __tablename__ = "taiga_account_links"
    __table_args__ = (
        UniqueConstraint("user_identity_id", "taiga_instance_id", name="uq_link_identity_instance"),
        Index("ix_link_identity_status", "user_identity_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_identity_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_identities.id", ondelete="CASCADE"), nullable=False
    )
    taiga_user_id: Mapped[int] = mapped_column(nullable=False)
    taiga_username: Mapped[str] = mapped_column(String(255), nullable=False)
    taiga_instance_id: Mapped[str] = mapped_column(String(2048), nullable=False)
    authentication_method: Mapped[str] = mapped_column(String(32), nullable=False)
    encrypted_credentials: Mapped[str] = mapped_column(Text, nullable=False)
    credentials_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    identity: Mapped[UserIdentityRow] = relationship(back_populates="account_links")


class AuditEventRow(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_actor_timestamp", "actor_id", "timestamp"),
        Index("ix_audit_correlation", "correlation_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_identities.id", ondelete="SET NULL")
    )
    client_id: Mapped[str | None] = mapped_column(String(255))
    tool_name: Mapped[str | None] = mapped_column(String(128))
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[str | None] = mapped_column(String(255))
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LinkChallengeRow(Base):
    __tablename__ = "link_challenges"
    __table_args__ = (Index("ix_link_challenge_expiry", "expires_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_identity_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_identities.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    csrf_hash: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class WorkflowExecutionRow(Base):
    __tablename__ = "workflow_executions"
    __table_args__ = (
        Index("ix_workflow_actor_created", "actor_id", "started_at"),
        Index("ix_workflow_status_expiry", "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_id: Mapped[UUID] = mapped_column(
        ForeignKey("user_identities.id", ondelete="CASCADE"), nullable=False
    )
    workflow_name: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="preview")
    approval_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_subject: Mapped[str | None] = mapped_column(String(255))
    completed_steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_resources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
