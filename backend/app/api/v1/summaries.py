"""Monthly AI summary (Phase 10 spec, ADR 0007): off unless AI_SUMMARY_PROVIDER is set."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel

from app.api.deps import get_now, get_origin, get_summary_enabled
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, Sm, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, jobs, summary
from app.db.models import Job

router = APIRouter(prefix="/periods", tags=["periods"])
Month = Annotated[str, Path(pattern=PERIOD_PATTERN)]


class SummaryIn(BaseModel):
    lang: Literal["el", "en"] = "el"


class SummaryText(BaseModel):
    text: str
    model: str
    lang: str
    written_at: datetime
    # What the provider was sent: counts only.
    facts: dict[str, Any]
    # Written from a run that is no longer the month's published one (or from before runs were
    # recorded), so its numbers may be out of date.
    stale: bool


class SummaryOut(BaseModel):
    enabled: bool
    writing: bool
    # Why the newest attempt failed, until one succeeds.
    error: str | None = None
    summary: SummaryText | None


class SummaryStarted(BaseModel):
    job_id: int


@router.get("/{period}/summary", dependencies=[Depends(require("runs:read"))])
async def get_summary(
    period: Month,
    sm: Sm,
    enabled: Annotated[bool, Depends(get_summary_enabled)],
) -> SummaryOut:
    async with sm() as db:
        job, writing, error = await summary.latest(db, period)
        current = await summary.published_run(db, first_day(period))
    text = None
    if job is not None and job.result is not None:
        written = {k: v for k, v in job.result.items() if k != "run_id"}
        stale = job.result.get("run_id") != current
        text = SummaryText(**written, written_at=job.updated_at, stale=stale)
    return SummaryOut(enabled=enabled, writing=writing, error=error, summary=text)


@router.post(
    "/{period}/summary",
    status_code=status.HTTP_202_ACCEPTED,
    responses={409: {"description": "Off, no published run, or one is being written"}},
)
async def start_summary(
    period: Month,
    body: SummaryIn,
    sm: Sm,
    user: Annotated[User, Depends(require("runs:create"))],
    enabled: Annotated[bool, Depends(get_summary_enabled)],
    now: Annotated[datetime, Depends(get_now)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> SummaryStarted:
    if not enabled:
        raise Problem(status.HTTP_409_CONFLICT, "The AI summary is off on this server")
    async with sm.begin() as db:
        if not await summary.is_published(db, first_day(period)):
            raise Problem(status.HTTP_409_CONFLICT, f"{period} has no published run")
        if (await summary.latest(db, period))[1]:  # one is being written
            raise Problem(status.HTTP_409_CONFLICT, f"A summary of {period} is being written")
        payload = {"period": period, "lang": body.lang}
        # It costs money, so a failed call is retried only twice.
        job_id = await jobs.add_job(
            db, summary.SUMMARY_JOB, payload, now=now, max_attempts=3, created_by=user.id
        )
        job = await db.get(Job, job_id)
        await audit.record(
            db,
            actor_id=user.id,
            action="summary.create",
            entity="job",
            entity_id=job_id,
            after=None if job is None else audit.snapshot(job),
            origin=origin,
        )
    return SummaryStarted(job_id=job_id)
