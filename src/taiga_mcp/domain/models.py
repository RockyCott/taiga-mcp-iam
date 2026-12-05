"""Framework-independent domain entities and value objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class IdentityStatus(StrEnum):
    ACTIVE = "active"
    DISABLED = "disabled"


class LinkStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"
    REAUTHENTICATION_REQUIRED = "reauthentication_required"


class AuthenticationMethod(StrEnum):
    APPLICATION_TOKEN = "application_token"
    BEARER_TOKEN = "bearer_token"


class WorkflowStatus(StrEnum):
    PREVIEW = "preview"
    APPROVED = "approved"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    EXPIRED = "expired"


class Verbosity(StrEnum):
    MINIMAL = "minimal"
    STANDARD = "standard"
    FULL = "full"


@dataclass(frozen=True, slots=True)
class ActorIdentity:
    provider_subject: str
    provider_issuer: str
    email: str | None = None
    display_name: str | None = None
    client_id: str | None = None
    scopes: frozenset[str] = field(default_factory=frozenset)

    @property
    def stable_key(self) -> tuple[str, str]:
        return (self.provider_issuer, self.provider_subject)


@dataclass(frozen=True, slots=True)
class StoredIdentity:
    id: UUID
    actor: ActorIdentity
    status: IdentityStatus = IdentityStatus.ACTIVE


@dataclass(frozen=True, slots=True)
class TaigaCredentials:
    method: AuthenticationMethod
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)
    expires_at: datetime | None = None

    def authorization_value(self) -> str:
        scheme = (
            "Application" if self.method is AuthenticationMethod.APPLICATION_TOKEN else "Bearer"
        )
        return f"{scheme} {self.access_token}"

    def refresh_due(self, *, now: datetime | None = None, leeway_seconds: int = 60) -> bool:
        if self.expires_at is None or self.method is AuthenticationMethod.APPLICATION_TOKEN:
            return False
        current = now or datetime.now(UTC)
        return self.expires_at.timestamp() <= current.timestamp() + leeway_seconds


@dataclass(frozen=True, slots=True)
class TaigaAccount:
    link_id: UUID
    identity_id: UUID
    taiga_user_id: int
    taiga_username: str
    credentials: TaigaCredentials
    status: LinkStatus


@dataclass(frozen=True, slots=True)
class WorkflowPlan:
    id: UUID
    actor_id: UUID
    workflow_name: str
    payload: dict[str, Any]
    status: WorkflowStatus
    expires_at: datetime
