"""Review workflow (plan 4.4). A case is keyed by device or customer, not by run, so it
outlives runs and keeps its history across periods. Filled from Phase 7."""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base, IdTimestamps
from app.db.models.core import USER_FK, one_of

SCHEMA = "core"
CASE_STATES = ("open", "investigating", "resolved", "approved_exception")
CASE_FK = "core.review_case.id"


class ReviewCase(IdTimestamps, Base):
    __tablename__ = "review_case"
    __table_args__ = (
        one_of("subject_type", ("device", "customer")),
        one_of("state", CASE_STATES),
        # One live case per device or customer; new runs link to it.
        Index(
            "uq_review_case_live_subject",
            "subject_type",
            "subject_key",
            unique=True,
            postgresql_where=text("state IN ('open', 'investigating')"),
        ),
        {"schema": SCHEMA},
    )

    subject_type: Mapped[str] = mapped_column(Text)
    subject_key: Mapped[str] = mapped_column(Text)
    # No link to core.period: a case outlives a month that was deleted (ADR 0009).
    opened_in_period: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(Text, server_default=text("'open'"))
    assignee_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    due_date: Mapped[date | None] = mapped_column(Date)
    resolution_code: Mapped[str | None] = mapped_column(Text)


class CaseNote(IdTimestamps, Base):
    __tablename__ = "case_note"
    __table_args__ = {"schema": SCHEMA}

    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(CASE_FK, ondelete="CASCADE"), index=True
    )
    author_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    body: Mapped[str] = mapped_column(Text)


class CaseEvent(IdTimestamps, Base):
    __tablename__ = "case_event"
    __table_args__ = (
        one_of("from_state", CASE_STATES),
        one_of("to_state", CASE_STATES),
        {"schema": SCHEMA},
    )

    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(CASE_FK, ondelete="CASCADE"), index=True
    )
    from_state: Mapped[str | None] = mapped_column(Text)
    to_state: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewCasePeriod(IdTimestamps, Base):
    """A month a case's subject was seen in: one row per case and month, from the month's
    published run. Republishing a month replaces its rows. run_id is NULL once that run was removed:
    the case waits for the month's new data (ADR 0009)."""

    __tablename__ = "review_case_period"
    __table_args__ = (UniqueConstraint("case_id", "period"), {"schema": SCHEMA})

    case_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey(CASE_FK, ondelete="CASCADE"), index=True
    )
    period: Mapped[date] = mapped_column(Date, index=True)
    run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recon.recon_run.id", ondelete="SET NULL"), index=True
    )
    outcome: Mapped[str] = mapped_column(Text)


MARK_STATUSES = ("billed_in_ax", "not_billable", "terminated", "duplicate", "other")


class DeviceMarkBatch(IdTimestamps, Base):
    """One change made by hand to many devices; deleting it undoes the change."""

    __tablename__ = "device_mark_batch"
    __table_args__ = {"schema": SCHEMA}

    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class DeviceMark(IdTimestamps, Base):
    """A product and status set by hand: labels, read by no result. The newest row of a device
    counts, and holds everything that is set, so one with neither clears the mark."""

    __tablename__ = "device_mark"
    __table_args__ = (
        one_of("status", MARK_STATUSES),
        UniqueConstraint("batch_id", "device_key"),
        {"schema": SCHEMA},
    )

    batch_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("core.device_mark_batch.id", ondelete="CASCADE")
    )
    device_key: Mapped[str] = mapped_column(Text, index=True)
    product: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    # The case this change resolved, and its state before, for undo.
    case_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey(CASE_FK, ondelete="SET NULL"), index=True
    )
    case_was: Mapped[str | None] = mapped_column(Text)
