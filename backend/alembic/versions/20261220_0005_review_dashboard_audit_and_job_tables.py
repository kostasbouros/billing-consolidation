"""review dashboard audit and job tables

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-20 22:20:53.168974
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS audit")
    op.create_table(
        "audit_log",
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["core.app_user.id"], name=op.f("fk_audit_log_actor_id_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        schema="audit",
    )
    op.create_index(op.f("ix_audit_log_at"), "audit_log", ["at"], unique=False, schema="audit")
    op.create_index(
        "ix_audit_log_entity_entity_id",
        "audit_log",
        ["entity", "entity_id"],
        unique=False,
        schema="audit",
    )
    op.create_table(
        "dashboard",
        sa.Column("owner_id", sa.BigInteger(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("layout", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schema_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "is_system_default", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["core.app_user.id"],
            name=op.f("fk_dashboard_owner_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dashboard")),
        schema="core",
    )
    op.create_index(
        op.f("ix_dashboard_owner_id"), "dashboard", ["owner_id"], unique=False, schema="core"
    )
    op.create_index(
        "uq_dashboard_one_system_default",
        "dashboard",
        ["is_system_default"],
        unique=True,
        schema="core",
        postgresql_where=sa.text("is_system_default"),
    )
    op.create_table(
        "idempotency_key",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["core.app_user.id"],
            name=op.f("fk_idempotency_key_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_idempotency_key")),
        sa.UniqueConstraint(
            "user_id", "endpoint", "key", name=op.f("uq_idempotency_key_user_id_endpoint_key")
        ),
        schema="core",
    )
    op.create_table(
        "job",
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default=sa.text("5"), nullable=False),
        sa.Column(
            "run_after", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("locked_by", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=True),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')", name=op.f("ck_job_status")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["core.app_user.id"], name=op.f("fk_job_created_by_app_user")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
        schema="core",
    )
    op.create_index(
        "ix_job_queued_run_after",
        "job",
        ["run_after"],
        unique=False,
        schema="core",
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_table(
        "dashboard_share",
        sa.Column("dashboard_id", sa.BigInteger(), nullable=False),
        sa.Column("grantee_user_id", sa.BigInteger(), nullable=True),
        sa.Column("grantee_role_id", sa.BigInteger(), nullable=True),
        sa.Column("granted_by", sa.BigInteger(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(grantee_user_id IS NULL) <> (grantee_role_id IS NULL)",
            name=op.f("ck_dashboard_share_one_grantee"),
        ),
        sa.ForeignKeyConstraint(
            ["dashboard_id"],
            ["core.dashboard.id"],
            name=op.f("fk_dashboard_share_dashboard_id_dashboard"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"],
            ["core.app_user.id"],
            name=op.f("fk_dashboard_share_granted_by_app_user"),
        ),
        sa.ForeignKeyConstraint(
            ["grantee_role_id"],
            ["core.role.id"],
            name=op.f("fk_dashboard_share_grantee_role_id_role"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["grantee_user_id"],
            ["core.app_user.id"],
            name=op.f("fk_dashboard_share_grantee_user_id_app_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dashboard_share")),
        sa.UniqueConstraint(
            "dashboard_id",
            "grantee_role_id",
            name=op.f("uq_dashboard_share_dashboard_id_grantee_role_id"),
        ),
        sa.UniqueConstraint(
            "dashboard_id",
            "grantee_user_id",
            name=op.f("uq_dashboard_share_dashboard_id_grantee_user_id"),
        ),
        schema="core",
    )
    op.create_table(
        "review_case",
        sa.Column("subject_type", sa.Text(), nullable=False),
        sa.Column("subject_key", sa.Text(), nullable=False),
        sa.Column("opened_in_period", sa.Date(), nullable=False),
        sa.Column("state", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("assignee_id", sa.BigInteger(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("resolution_code", sa.Text(), nullable=True),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('open', 'investigating', 'resolved', 'approved_exception')",
            name=op.f("ck_review_case_state"),
        ),
        sa.CheckConstraint(
            "subject_type IN ('device', 'customer')", name=op.f("ck_review_case_subject_type")
        ),
        sa.ForeignKeyConstraint(
            ["assignee_id"], ["core.app_user.id"], name=op.f("fk_review_case_assignee_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["opened_in_period"],
            ["core.period.period"],
            name=op.f("fk_review_case_opened_in_period_period"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_case")),
        schema="core",
    )
    op.create_index(
        "uq_review_case_live_subject",
        "review_case",
        ["subject_type", "subject_key"],
        unique=True,
        schema="core",
        postgresql_where=sa.text("state IN ('open', 'investigating')"),
    )
    op.create_table(
        "case_event",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("from_state", sa.Text(), nullable=True),
        sa.Column("to_state", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "from_state IN ('open', 'investigating', 'resolved', 'approved_exception')",
            name=op.f("ck_case_event_from_state"),
        ),
        sa.CheckConstraint(
            "to_state IN ('open', 'investigating', 'resolved', 'approved_exception')",
            name=op.f("ck_case_event_to_state"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["core.app_user.id"], name=op.f("fk_case_event_actor_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["core.review_case.id"],
            name=op.f("fk_case_event_case_id_review_case"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_event")),
        schema="core",
    )
    op.create_index(
        op.f("ix_case_event_case_id"), "case_event", ["case_id"], unique=False, schema="core"
    )
    op.create_table(
        "case_note",
        sa.Column("case_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["core.app_user.id"], name=op.f("fk_case_note_author_id_app_user")
        ),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["core.review_case.id"],
            name=op.f("fk_case_note_case_id_review_case"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_case_note")),
        schema="core",
    )
    op.create_index(
        op.f("ix_case_note_case_id"), "case_note", ["case_id"], unique=False, schema="core"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_case_note_case_id"), table_name="case_note", schema="core")
    op.drop_table("case_note", schema="core")
    op.drop_index(op.f("ix_case_event_case_id"), table_name="case_event", schema="core")
    op.drop_table("case_event", schema="core")
    op.drop_index(
        "uq_review_case_live_subject",
        table_name="review_case",
        schema="core",
        postgresql_where=sa.text("state IN ('open', 'investigating')"),
    )
    op.drop_table("review_case", schema="core")
    op.drop_table("dashboard_share", schema="core")
    op.drop_index(
        "ix_job_queued_run_after",
        table_name="job",
        schema="core",
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.drop_table("job", schema="core")
    op.drop_table("idempotency_key", schema="core")
    op.drop_index(
        "uq_dashboard_one_system_default",
        table_name="dashboard",
        schema="core",
        postgresql_where=sa.text("is_system_default"),
    )
    op.drop_index(op.f("ix_dashboard_owner_id"), table_name="dashboard", schema="core")
    op.drop_table("dashboard", schema="core")
    op.drop_index("ix_audit_log_entity_entity_id", table_name="audit_log", schema="audit")
    op.drop_index(op.f("ix_audit_log_at"), table_name="audit_log", schema="audit")
    op.drop_table("audit_log", schema="audit")
    op.execute("DROP SCHEMA IF EXISTS audit")
