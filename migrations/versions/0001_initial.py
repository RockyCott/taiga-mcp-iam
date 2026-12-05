"""Initial identity, credential, audit, linking, and workflow schema."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_identities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_subject", sa.String(255), nullable=False),
        sa.Column("provider_issuer", sa.String(2048), nullable=False),
        sa.Column("email", sa.String(320)),
        sa.Column("display_name", sa.String(255)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_issuer", "provider_subject", name="uq_identity_issuer_subject"
        ),
    )
    op.create_index("ix_identity_status", "user_identities", ["status"])
    op.create_table(
        "taiga_account_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_identity_id", sa.Uuid(), nullable=False),
        sa.Column("taiga_user_id", sa.Integer(), nullable=False),
        sa.Column("taiga_username", sa.String(255), nullable=False),
        sa.Column("taiga_instance_id", sa.String(2048), nullable=False),
        sa.Column("authentication_method", sa.String(32), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False),
        sa.Column("credentials_expires_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_identity_id"], ["user_identities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_identity_id", "taiga_instance_id", name="uq_link_identity_instance"
        ),
    )
    op.create_index(
        "ix_link_identity_status", "taiga_account_links", ["user_identity_id", "status"]
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("client_id", sa.String(255)),
        sa.Column("tool_name", sa.String(128)),
        sa.Column("operation", sa.String(64), nullable=False),
        sa.Column("resource_type", sa.String(64)),
        sa.Column("resource_id", sa.String(255)),
        sa.Column("correlation_id", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("detail", sa.JSON()),
        sa.Column(
            "timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["user_identities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_actor_timestamp", "audit_events", ["actor_id", "timestamp"])
    op.create_index("ix_audit_correlation", "audit_events", ["correlation_id"])
    op.create_table(
        "link_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_identity_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("csrf_hash", sa.String(64)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_identity_id"], ["user_identities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_link_challenge_expiry", "link_challenges", ["expires_at"])
    op.create_table(
        "workflow_executions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("workflow_name", sa.String(128), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("plan_payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("approval_token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_by_subject", sa.String(255)),
        sa.Column("completed_steps", sa.JSON(), nullable=False),
        sa.Column("created_resources", sa.JSON(), nullable=False),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["actor_id"], ["user_identities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workflow_actor_created", "workflow_executions", ["actor_id", "started_at"])
    op.create_index("ix_workflow_status_expiry", "workflow_executions", ["status", "expires_at"])


def downgrade() -> None:
    op.drop_table("workflow_executions")
    op.drop_table("link_challenges")
    op.drop_table("audit_events")
    op.drop_table("taiga_account_links")
    op.drop_table("user_identities")
