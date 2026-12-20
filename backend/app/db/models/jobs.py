"""Background jobs and idempotency keys (Phase 3 spec; not in plan section 4).

core.job is the job queue: the worker claims a queued job with FOR UPDATE SKIP LOCKED.
core.idempotency_key stores the outcome of a creating request per key, so a retry is safe.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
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
from app.db.models.core import USER_FK, one_of

SCHEMA = "core"
JOB_STATUSES = ("queued", "running", "succeeded", "failed")


class Job(IdTimestamps, Base):
    __tablename__ = "job"
    __table_args__ = (
        one_of("status", JOB_STATUSES),
        Index(
            "ix_job_queued_run_after",
            "run_after",
            postgresql_where=text("status = 'queued'"),
        ),
        {"schema": SCHEMA},
    )

    kind: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(Text, server_default=text("'queued'"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, server_default=text("5"))
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_by: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # An error code and a message naming file, sheet, row and column, never a cell value.
    last_error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_by: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(USER_FK))


class IdempotencyKey(IdTimestamps, Base):
    __tablename__ = "idempotency_key"
    __table_args__ = (UniqueConstraint("user_id", "endpoint", "key"), {"schema": SCHEMA})

    key: Mapped[str] = mapped_column(Text)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey(USER_FK, ondelete="CASCADE"))
    endpoint: Mapped[str] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int] = mapped_column(Integer)
    response: Mapped[Any] = mapped_column(JSONB)
