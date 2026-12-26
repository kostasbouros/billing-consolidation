"""core schema (plan 4.1): identity, reference data and rules. Dashboards are in dashboards.py."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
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
    # Phase 5: TOTP for administrators. The secret is Fernet-encrypted (app.auth.secret_box).
    totp_secret_enc: Mapped[str | None] = mapped_column(Text)
    totp_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger)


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
    # Set when the second sign-in step is done (administrators); NULL until then.
    mfa_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    """CHECK that a text column holds one of a fixed set of values."""
    listed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({listed})", name=column)


USER_FK = "core.app_user.id"
PERIOD_STATUSES = ("open", "in_review", "locked")
SOURCES = ("invoice_3dt", "ax", "unit_listing")  # app.imports.profiles.Source
RULE_CATEGORIES = ("disregard", "routes", "template", "standby", "once", "own")
REGIONS = ("greece", "international")  # app.recon.engine region values


class Period(IdTimestamps, Base):
    """A billing month. `period` is the first day of the month."""

    __tablename__ = "period"
    __table_args__ = (
        one_of("status", PERIOD_STATUSES),
        CheckConstraint("extract(day from period) = 1", name="first_of_month"),
        {"schema": SCHEMA},
    )

    period: Mapped[date] = mapped_column(Date, unique=True)
    status: Mapped[str] = mapped_column(Text, server_default=text("'open'"))
    locked_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Customer(IdTimestamps, Base):
    __tablename__ = "customer"
    __table_args__ = {"schema": SCHEMA}

    ax_billing_code: Mapped[str | None] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    segment: Mapped[str | None] = mapped_column(Text)  # AX Γραμμή επιχ/σης
    is_internal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text)


class CustomerAlias(IdTimestamps, Base):
    """A customer name as one source writes it. customer_id NULL = waiting in the mapping queue."""

    __tablename__ = "customer_alias"
    __table_args__ = (
        UniqueConstraint("source", "normalised_key"),
        one_of("source", SOURCES),
        one_of("match_type", ("auto_device", "manual", "suggested")),
        {"schema": SCHEMA},
    )

    source: Mapped[str] = mapped_column(Text)
    raw_name: Mapped[str] = mapped_column(Text)
    normalised_key: Mapped[str] = mapped_column(Text)
    customer_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("core.customer.id"), index=True
    )
    match_type: Mapped[str | None] = mapped_column(Text)
    confirmed_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class Distributor(IdTimestamps, Base):
    """A 3DTracking distributor or reseller (ADR 0017). name_key: engine.company_key(name). One
    that files or runs use is hidden (removed_at), never deleted, so they keep its name. region:
    what rules test for its devices (ADR 0018), not the Greece/International tag of an invoice."""

    __tablename__ = "distributor"
    __table_args__ = {"schema": SCHEMA}

    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text, unique=True)
    region: Mapped[str | None] = mapped_column(Text)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


DISTRIBUTOR_FK = "core.distributor.id"


class RuleSet(IdTimestamps, Base):
    """A version of the classification rules. A run records the version it used."""

    __tablename__ = "rule_set"
    __table_args__ = {"schema": SCHEMA}

    version: Mapped[int] = mapped_column(Integer, unique=True)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class RuleCategory(IdTimestamps, Base):
    """A category users made (ADR 0016). Its key never changes; a new name shows everywhere."""

    __tablename__ = "rule_category"
    __table_args__ = {"schema": SCHEMA}

    key: Mapped[str] = mapped_column(Text, unique=True)
    name_el: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)


CATEGORY_FK = "core.rule_category.id"

# The categories a version of the rules holds, in the order they are tried.
rule_set_category = Table(
    "rule_set_category",
    Base.metadata,
    Column("rule_set_id", ForeignKey("core.rule_set.id", ondelete="CASCADE"), primary_key=True),
    Column("category_id", ForeignKey(CATEGORY_FK), primary_key=True),
    Column("position", Integer, nullable=False),
    schema=SCHEMA,
)


class Rule(IdTimestamps, Base):
    """One rule. Within a category, rules are tried in `position` order; the rules of all own
    categories share one order."""

    __tablename__ = "rule"
    __table_args__ = (
        UniqueConstraint("rule_set_id", "category", "position"),
        one_of("category", RULE_CATEGORIES),
        one_of("applies_to", ("all", "no_match", "td_only")),
        CheckConstraint("(category = 'own') = (own_category_id IS NOT NULL)", name="own_category"),
        CheckConstraint("extract(day from valid_from) = 1", name="valid_from_first_of_month"),
        CheckConstraint("extract(day from valid_to) = 1", name="valid_to_first_of_month"),
        {"schema": SCHEMA},
    )

    rule_set_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.rule_set.id", ondelete="CASCADE")
    )
    category: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    pattern: Mapped[str] = mapped_column(Text)
    field: Mapped[str] = mapped_column(Text, server_default=text("'3dt_company'"))
    # [{field, op, value}]; NULL: only `pattern`, tested on the 3DT company (app.db.reference)
    conditions: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB(none_as_null=True))
    own_category_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(CATEGORY_FK))
    applies_to: Mapped[str] = mapped_column(Text, server_default=text("'all'"))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)


class ImportProfile(IdTimestamps, Base):
    """app.imports.profiles.Profile as JSON: header row, signature, columns, dropped, sheets."""

    __tablename__ = "import_profile"
    __table_args__ = (one_of("source_type", SOURCES), {"schema": SCHEMA})

    source_type: Mapped[str] = mapped_column(Text, unique=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSONB)
    schema_version: Mapped[int] = mapped_column(Integer, server_default=text("1"))


class ImportMatch(IdTimestamps, Base):
    """Columns a person matched by hand, reused for later files with those headings (ADR 0010).
    columns: field -> heading in the file. One per set of headings; headings only, no values."""

    __tablename__ = "import_match"
    __table_args__ = (one_of("source_type", SOURCES), {"schema": SCHEMA})

    source_type: Mapped[str] = mapped_column(Text)
    headings_key: Mapped[str] = mapped_column(Text, unique=True)
    header_row: Mapped[int] = mapped_column(Integer)
    columns: Mapped[dict[str, str]] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class InvoiceRegion(IdTimestamps, Base):
    """3DT invoice number -> region. Set on the first run that sees the invoice, then editable."""

    __tablename__ = "invoice_region"
    __table_args__ = (one_of("region", REGIONS), {"schema": SCHEMA})

    invoice_no: Mapped[str] = mapped_column(Text, unique=True)
    region: Mapped[str] = mapped_column(Text)


class Setting(IdTimestamps, Base):
    __tablename__ = "setting"
    __table_args__ = {"schema": SCHEMA}

    key: Mapped[str] = mapped_column(Text, unique=True)
    value: Mapped[Any] = mapped_column(JSONB)
    description: Mapped[str] = mapped_column(Text)


class LoginAttempt(IdTimestamps, Base):
    """Rate limiting and lockout state (Phase 5). Only a hash of the e-mail is kept."""

    __tablename__ = "login_attempt"
    __table_args__ = (
        Index("ix_login_attempt_email_hash_at", "email_hash", "at"),
        {"schema": SCHEMA},
    )

    email_hash: Mapped[str] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(INET)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    succeeded: Mapped[bool] = mapped_column(Boolean)


class PasswordResetToken(IdTimestamps, Base):
    """A one-time link an administrator issues (phase 5). Only the SHA-256 of the token is
    stored, so a database read gives no usable link."""

    __tablename__ = "password_reset_token"
    __table_args__ = {"schema": SCHEMA}

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(USER_FK, ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class RecoveryCode(IdTimestamps, Base):
    """One of a user's eight single-use sign-in codes. Only the SHA-256 is stored."""

    __tablename__ = "recovery_code"
    __table_args__ = {"schema": SCHEMA}

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(USER_FK, ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(Text, unique=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UiLanguage(IdTimestamps, Base):
    """A language of the screens beyond the built-in Greek and English (ADR 0008)."""

    __tablename__ = "ui_language"
    __table_args__ = {"schema": SCHEMA}

    code: Mapped[str] = mapped_column(Text, unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class UiText(IdTimestamps, Base):
    """One screen text in one language, written by the AI or a person. The original stays in the
    web app; `english` is the original it was made from, so a changed one is noticed. A null text
    needs a person; `question` is what the AI asked."""

    __tablename__ = "ui_text"
    __table_args__ = (
        UniqueConstraint("lang", "key"),
        one_of("source", ("ai", "person")),
        {"schema": SCHEMA},
    )

    lang: Mapped[str] = mapped_column(Text)
    key: Mapped[str] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    question: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    english: Mapped[str] = mapped_column(Text)
