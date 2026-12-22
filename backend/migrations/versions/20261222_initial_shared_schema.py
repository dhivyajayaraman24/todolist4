"""Create initial shared schema."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261222_initial_shared_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create task, account, provider, session and seed tables."""
    op.create_table(
        "task",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("length(trim(title)) > 0"),
        sa.CheckConstraint("status IN ('open', 'completed')"),
    )
    op.create_index("ix_task_status_id", "task", ["status", "id"])

    op.create_table(
        "preview_account",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "initial_login",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )

    op.create_table(
        "provider_identity",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("provider_name", sa.Text(), nullable=False),
        sa.Column("provider_subject", sa.Text(), nullable=False),
        sa.Column("tenant_id", sa.Text(), nullable=True),
        sa.Column(
            "account_id",
            sa.Text(),
            sa.ForeignKey("preview_account.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("identity_provenance", sa.Text(), nullable=False),
        sa.Column("verification_state", sa.Text(), nullable=True),
        sa.Column("verification_nonce", sa.Text(), nullable=True),
        sa.Column("membership_status", sa.Text(), nullable=True),
        sa.Column(
            "last_successful_verification_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "inactive_recognized_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("provider_name", "provider_subject"),
    )

    op.create_table(
        "server_session",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("session_digest", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "account_id",
            sa.Text(),
            sa.ForeignKey("preview_account.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "provider_identity_id",
            sa.Text(),
            sa.ForeignKey("provider_identity.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("identity_provenance", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "invalidated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("provider_name", sa.Text(), nullable=True),
        sa.Column("provider_subject", sa.Text(), nullable=True),
        sa.Column("verification_state", sa.Text(), nullable=True),
        sa.Column("verification_nonce", sa.Text(), nullable=True),
        sa.Column("csrf_token_digest", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_server_session_digest_active",
        "server_session",
        ["session_digest", "expires_at", "invalidated_at"],
    )

    op.create_table(
        "auth_flow_state",
        sa.Column("state_digest", sa.Text(), primary_key=True),
        sa.Column("nonce", sa.Text(), nullable=False),
        sa.Column("code_verifier", sa.Text(), nullable=False),
        sa.Column("return_path", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )

    op.create_table(
        "seed_bookkeeping",
        sa.Column("seed_key", sa.Text(), primary_key=True),
        sa.Column(
            "applied_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("details", sa.Text(), nullable=True),
    )

    op.create_table(
        "audit_event",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "account_id",
            sa.Text(),
            sa.ForeignKey("preview_account.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "provider_identity_id",
            sa.Text(),
            sa.ForeignKey("provider_identity.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "task_id",
            sa.Text(),
            sa.ForeignKey("task.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("metadata", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "event_type IN ("
            "'access_denied', 'task_created', 'task_completed'"
            ")"
        ),
    )
    op.create_index(
        "ix_audit_event_type_occurred",
        "audit_event",
        ["event_type", "occurred_at"],
    )


def downgrade() -> None:
    """Drop the initial shared schema."""
    op.drop_index("ix_audit_event_type_occurred", table_name="audit_event")
    op.drop_table("audit_event")
    op.drop_table("seed_bookkeeping")
    op.drop_table("auth_flow_state")
    op.drop_index(
        "ix_server_session_digest_active",
        table_name="server_session",
    )
    op.drop_table("server_session")
    op.drop_table("provider_identity")
    op.drop_table("preview_account")
    op.drop_index("ix_task_status_id", table_name="task")
    op.drop_table("task")
