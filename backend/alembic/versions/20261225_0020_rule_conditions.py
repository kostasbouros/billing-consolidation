"""a rule may have conditions on several fields

Only adds a nullable column, so the version before this one keeps working: it reads such a rule's
pattern, which matches nothing. NULL means the rule is one pattern on the 3DT company, as before;
rules already stored are not touched.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-25 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rule",
        sa.Column("conditions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        schema="core",
    )


def downgrade() -> None:
    op.drop_column("rule", "conditions", schema="core")
