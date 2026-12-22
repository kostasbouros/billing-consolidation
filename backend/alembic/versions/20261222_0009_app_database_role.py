"""app database role

The app works as portal_app: it may read and write every app table, but may only add and read
audit rows, so Postgres refuses any UPDATE, DELETE or TRUNCATE of audit.audit_log (phase-5
spec). The login user owns the tables, runs migrations, and switches to portal_app on connect
(setting DATABASE_ROLE). A role belongs to the whole server, so it is created only if missing
and is not dropped on downgrade.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 09:47:34.920379
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE = "portal_app"
WRITABLE = ("core", "staging", "recon")
ALL_SCHEMAS = (*WRITABLE, "audit")


def upgrade() -> None:
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE}') THEN
                CREATE ROLE {ROLE} NOLOGIN;
            END IF;
            -- The login user must be a member to switch to the role (a superuser always may).
            EXECUTE format('GRANT {ROLE} TO %I', current_user);
        END
        $$
        """
    )
    for schema in ALL_SCHEMAS:
        op.execute(f"GRANT USAGE ON SCHEMA {schema} TO {ROLE}")
        op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {ROLE}")
        op.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} "
            f"GRANT USAGE, SELECT ON SEQUENCES TO {ROLE}"
        )
    for schema in WRITABLE:
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO {ROLE}"
        )
        op.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} "
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE}"
        )
    # Audit: add and read only, now and for any later table in the schema.
    op.execute(f"GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA audit TO {ROLE}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA audit GRANT SELECT, INSERT ON TABLES TO {ROLE}")


def downgrade() -> None:
    for schema in ALL_SCHEMAS:
        op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} REVOKE ALL ON TABLES FROM {ROLE}")
        op.execute(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} REVOKE ALL ON SEQUENCES FROM {ROLE}"
        )
        op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA {schema} FROM {ROLE}")
        op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA {schema} FROM {ROLE}")
        op.execute(f"REVOKE USAGE ON SCHEMA {schema} FROM {ROLE}")
