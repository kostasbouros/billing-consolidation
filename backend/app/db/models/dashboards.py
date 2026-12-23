"""Per-user dashboards (plan 4.1, ADR 0006). Filled from Phase 6."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, IdTimestamps
from app.db.models.core import USER_FK

SCHEMA = "core"


class Dashboard(IdTimestamps, Base):
    """owner_id NULL = the system default or, with a team, a ready-made one.
    layout: widgets with type, config, x, y, w, h."""

    __tablename__ = "dashboard"
    __table_args__ = (
        Index(
            "uq_dashboard_one_system_default",
            "is_system_default",
            unique=True,
            postgresql_where=text("is_system_default"),
        ),
        Index(
            "uq_dashboard_one_default_copy_per_owner",
            "owner_id",
            unique=True,
            postgresql_where=text("is_default_copy"),
        ),
        {"schema": SCHEMA},
    )

    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(USER_FK, ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(Text)
    layout: Mapped[dict[str, Any]] = mapped_column(JSONB)
    schema_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    is_system_default: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # A ready-made team dashboard (app.dashboards.catalogue.TEAM_DASHBOARDS), read-only to all.
    team: Mapped[str | None] = mapped_column(Text, unique=True)
    # A user's own saved version of the system default; "reset" deletes it (phase-6 spec).
    is_default_copy: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class DashboardShare(IdTimestamps, Base):
    """View-only share with exactly one user or one role."""

    __tablename__ = "dashboard_share"
    __table_args__ = (
        CheckConstraint(
            "(grantee_user_id IS NULL) <> (grantee_role_id IS NULL)", name="one_grantee"
        ),
        UniqueConstraint("dashboard_id", "grantee_user_id"),
        UniqueConstraint("dashboard_id", "grantee_role_id"),
        {"schema": SCHEMA},
    )

    dashboard_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.dashboard.id", ondelete="CASCADE")
    )
    grantee_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(USER_FK, ondelete="CASCADE")
    )
    grantee_role_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.role.id", ondelete="CASCADE")
    )
    granted_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
