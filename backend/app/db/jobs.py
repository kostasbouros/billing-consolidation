"""Job queue on core.job (Phase 3 spec; the plan's fallback to Procrastinate).

A worker claims the oldest due job with FOR UPDATE SKIP LOCKED, runs its handler outside that
transaction, then records the outcome. Handlers must be re-entrant: a job whose worker died is
queued again and may run twice.

Errors:
- ImportFileError (and PermanentJobError): the job fails at once; its message is stored, since
  those messages name files, sheets, rows and columns, never cell values.
- Anything else is transient: retried with jittered exponential backoff until max_attempts.
  Only the exception type is stored, because its message may hold a cell value.
"""

import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import Job
from app.imports.errors import ImportFileError

log = logging.getLogger("app.jobs")

Handler = Callable[[dict[str, Any], async_sessionmaker[AsyncSession]], Awaitable[dict[str, Any]]]
Rand = Callable[[], float]  # uniform in [0, 1)

BACKOFF_BASE = timedelta(seconds=30)
BACKOFF_CAP = timedelta(minutes=15)
STALE_AFTER = timedelta(minutes=30)  # longer than any import or run


class PermanentJobError(Exception):
    """A job that cannot succeed by retrying. Its message must hold no cell values."""


def backoff(attempts: int, *, rand: Rand) -> timedelta:
    """Exponential from BACKOFF_BASE, capped, with jitter: between half and all of it."""
    delay = min(BACKOFF_CAP, BACKOFF_BASE * 2 ** (attempts - 1))
    return delay * (0.5 + rand() / 2)


async def enqueue(
    sm: async_sessionmaker[AsyncSession],
    kind: str,
    payload: dict[str, Any],
    *,
    now: datetime,
    max_attempts: int = 5,
    created_by: int | None = None,
) -> int:
    async with sm.begin() as db:
        return await add_job(
            db, kind, payload, now=now, max_attempts=max_attempts, created_by=created_by
        )


async def add_job(
    db: AsyncSession,
    kind: str,
    payload: dict[str, Any],
    *,
    now: datetime,
    max_attempts: int = 5,
    created_by: int | None = None,
) -> int:
    """Add a job inside the caller's transaction, so it commits with the work that needs it."""
    job = Job(
        kind=kind,
        payload=payload,
        run_after=now,
        max_attempts=max_attempts,
        created_by=created_by,
    )
    db.add(job)
    await db.flush()
    return job.id


async def enqueue_if_due(
    sm: async_sessionmaker[AsyncSession],
    kind: str,
    payload: dict[str, Any],
    *,
    every: timedelta,
    now: datetime,
) -> int | None:
    """Add a periodic job unless one of its kind was added within `every`; None if not due.
    The advisory lock keeps two workers from both adding it."""
    async with sm.begin() as db:
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(kind))))
        recent = await db.scalar(
            select(Job.id).where(Job.kind == kind, Job.run_after > now - every).limit(1)
        )
        if recent is not None:
            return None
        return await add_job(db, kind, payload, now=now, max_attempts=3)


async def claim(db: AsyncSession, worker_id: str, *, now: datetime) -> Job | None:
    """Mark the oldest due job running and return it; None if there is none to take."""
    due = (
        select(Job.id)
        .where(Job.status == "queued", Job.run_after <= now)
        .order_by(Job.run_after, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    return await db.scalar(
        update(Job)
        .where(Job.id == due)
        .values(status="running", locked_by=worker_id, locked_at=now, attempts=Job.attempts + 1)
        .returning(Job)
    )


def _error_text(exc: Exception) -> str:
    if isinstance(exc, ImportFileError | PermanentJobError):
        return f"{type(exc).__name__}: {exc}"
    return type(exc).__name__


async def _finish(sm: async_sessionmaker[AsyncSession], job_id: int, **values: Any) -> None:
    async with sm.begin() as db:
        await db.execute(
            update(Job).where(Job.id == job_id).values(locked_by=None, locked_at=None, **values)
        )


async def process_one(
    sm: async_sessionmaker[AsyncSession],
    handlers: Mapping[str, Handler],
    worker_id: str,
    *,
    now: datetime,
    rand: Rand,
) -> bool:
    """Claim and run one job. Returns False when nothing was due."""
    async with sm.begin() as db:
        job = await claim(db, worker_id, now=now)
    if job is None:
        return False
    handler = handlers.get(job.kind)
    if handler is None:
        await _finish(sm, job.id, status="failed", last_error=f"unknown job kind '{job.kind}'")
        return True
    try:
        result = await handler(job.payload, sm)
    except Exception as exc:
        permanent = isinstance(exc, ImportFileError | PermanentJobError)
        error = _error_text(exc)
        if permanent or job.attempts >= job.max_attempts:
            log.warning("job %s (%s) failed: %s", job.id, job.kind, type(exc).__name__)
            await _finish(sm, job.id, status="failed", last_error=error)
        else:
            log.info("job %s (%s) will be retried: %s", job.id, job.kind, type(exc).__name__)
            await _finish(
                sm,
                job.id,
                status="queued",
                last_error=error,
                run_after=now + backoff(job.attempts, rand=rand),
            )
        return True
    await _finish(sm, job.id, status="succeeded", result=result, last_error=None)
    return True


async def requeue_stale(sm: async_sessionmaker[AsyncSession], *, now: datetime) -> int:
    """Queue again the running jobs whose worker has held them longer than STALE_AFTER."""
    async with sm.begin() as db:
        rows = await db.execute(
            update(Job)
            .where(Job.status == "running", Job.locked_at < now - STALE_AFTER)
            .values(status="queued", locked_by=None, locked_at=None, run_after=now)
            .returning(Job.id)
        )
        return len(rows.all())
