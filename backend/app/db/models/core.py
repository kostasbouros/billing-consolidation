"""core schema, identity part (plan 4.1). The rest of core arrives in Phase 3."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Table,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, IdTimestamps

SCHEMA = "core"

role_permission = Table(
    "role_permission",
    Base.metadata,
    Column("role_id", ForeignKey("core.role.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("core.permission.id", ondelete="CASCADE"), primary_key=True),
    schema=SCHEMA,
)

user_role = Table(
    "user_role",
    Base.metadata,
    Column("user_id", ForeignKey("core.app_user.id", ondelete="CASCADE"), primary_key=True),
    Column("role_id", ForeignKey("core.role.id", ondelete="CASCADE"), primary_key=True),
    schema=SCHEMA,
)


class AppUser(IdTimestamps, Base):
    __tablename__ = "app_user"
    __table_args__ = (
        Index("uq_app_user_email_lower", func.lower(text("email")), unique=True),
        {"schema": SCHEMA},
    )

    email: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    sso_subject: Mapped[str | None] = mapped_column(Text, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Role(IdTimestamps, Base):
    __tablename__ = "role"
    __table_args__ = {"schema": SCHEMA}

    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)


class Permission(IdTimestamps, Base):
    __tablename__ = "permission"
    __table_args__ = {"schema": SCHEMA}

    code: Mapped[str] = mapped_column(Text, unique=True)
    description: Mapped[str] = mapped_column(Text)


class UserSession(IdTimestamps, Base):
    """Server-side session. Only the SHA-256 of the cookie token is stored."""

    __tablename__ = "user_session"
    __table_args__ = {"schema": SCHEMA}

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.app_user.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
