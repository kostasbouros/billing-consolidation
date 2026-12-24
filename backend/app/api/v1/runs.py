"""Reconciliation runs (plan 6.3, Phase 4 spec).

Who sees what: a user holding runs:create (Administrator, Billing manager, Analyst) sees every
run; anyone else with runs:read (Viewer, Auditor) sees published runs only, and an unpublished
run is a 404 to them, not a 403, so its existence is not revealed (plan 6.5).
"""

import hashlib
import json
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_now, get_origin, get_sm
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, batches, jobs, runs
from app.db.models import IdempotencyKey, Period, ReconRun, RuleSet
from app.recon.engine import ENGINE_VERSION

router = APIRouter(prefix="/runs", tags=["runs"])

START_ENDPOINT = "POST /runs"
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
RUN_NOT_FOUND = "Run not found"


def sees_unpublished(user: User) -> bool:
    return "runs:create" in user.permissions


class RunIn(BaseModel):
    period: str = Field(pattern=PERIOD_PATTERN, examples=["2026-11"])


class RunStarted(BaseModel):
    run_id: int
    job_id: int


class RunOut(BaseModel):
    id: int
    period: str
    status: str
    td_batch_ids: list[int]
    ax_batch_ids: list[int]
    unit_batch_id: int | None = Field(description="The newest of unit_batch_ids")
    unit_batch_ids: list[int]
    rule_set_id: int | None
    engine_version: str
    started_by: int | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    published_by: int | None
    published_at: datetime | None
    totals: dict[str, Any] | None
    integrity_ok: bool | None
    integrity_failures: dict[str, str] | None

    @classmethod
    def of(cls, r: ReconRun) -> "RunOut":
        return cls(
            id=r.id,
            period=r.period.strftime("%Y-%m"),
            status=r.status,
            td_batch_ids=list(r.td_batch_ids),
            ax_batch_ids=list(r.ax_batch_ids),
            unit_batch_id=r.unit_batch_id,
            unit_batch_ids=list(r.unit_batch_ids),
            rule_set_id=r.rule_set_id,
            engine_version=r.engine_version,
            started_by=r.started_by,
            created_at=r.created_at,
            started_at=r.started_at,
            finished_at=r.finished_at,
            published_by=r.published_by,
            published_at=r.published_at,
            totals=r.totals,
            integrity_ok=r.integrity_ok,
            integrity_failures=r.integrity_failures,
        )


async def _create(
    db: AsyncSession, user: User, period: str, now: datetime, origin: audit.Origin
) -> RunStarted:
    day = first_day(period)
    # Locking the month's row serialises two starts for the same month.
    month = await db.scalar(select(Period).where(Period.period == day).with_for_update())
    if month is None:
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is not open; open it first")
    if month.status == "locked":
        raise Problem(status.HTTP_409_CONFLICT, f"Period {period} is locked")
    running = await runs.run_in_progress(db, day)
    if running is not None:
        raise Problem(
            status.HTTP_409_CONFLICT,
            f"A run of {period} is already queued or running",
            run_id=running,
        )
    inputs = await runs.ready_inputs(db, day)
    if inputs.missing:
        raise Problem(
            status.HTTP_409_CONFLICT,
            f"No ready import of {period} for: {', '.join(inputs.missing)}",
            missing=inputs.missing,
        )
    rule_set_id = await db.scalar(select(RuleSet.id).order_by(RuleSet.version.desc()).limit(1))
    run = ReconRun(
        period=day,
        td_batch_ids=inputs.td_batch_ids,
        ax_batch_ids=inputs.ax_batch_ids,
        unit_batch_id=inputs.unit_batch_ids[0],
        unit_batch_ids=inputs.unit_batch_ids,
        rule_set_id=rule_set_id,
        engine_version=ENGINE_VERSION,
        started_by=user.id,
    )
    db.add(run)
    await db.flush()
    await db.refresh(run)  # server defaults (status) for the audit row
    await audit.record(
        db,
        actor_id=user.id,
        action="run.create",
        entity="run",
        entity_id=run.id,
        after=audit.snapshot(run),
        origin=origin,
    )
    job_id = await jobs.add_job(
        db, runs.RUN_JOB, {"run_id": run.id}, now=now, max_attempts=3, created_by=user.id
    )
    return RunStarted(run_id=run.id, job_id=job_id)


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=RunStarted,
    responses={
        409: {
            "description": "Month not open or locked, a run already in progress, "
            "or a source with no ready import (listed in `missing`)"
        },
        422: {"description": "Idempotency-Key reused for a different request"},
    },
)
async def start_run(
    body: RunIn,
    sm: Sm,
    user: Annotated[User, Depends(require("runs:create"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Any:
    request_hash = hashlib.sha256(json.dumps([body.period]).encode()).hexdigest()
    async with sm.begin() as db:
        if idempotency_key is not None:
            earlier = await batches.idempotent_response(
                db, user.id, START_ENDPOINT, idempotency_key
            )
            if earlier is not None:
                if earlier.request_hash != request_hash:
                    raise Problem(
                        status.HTTP_422_UNPROCESSABLE_CONTENT,
                        "This Idempotency-Key was used for a different request",
                    )
                return JSONResponse(earlier.response, status_code=earlier.status_code)
        result = await _create(db, user, body.period, now, origin)
        if idempotency_key is not None:
            db.add(
                IdempotencyKey(
                    key=idempotency_key,
                    user_id=user.id,
                    endpoint=START_ENDPOINT,
                    request_hash=request_hash,
                    status_code=status.HTTP_202_ACCEPTED,
                    response=result.model_dump(),
                )
            )
    return result


@router.get("")
async def list_runs(
    sm: Sm,
    user: Annotated[User, Depends(require("runs:read"))],
    period: Annotated[str | None, Query(pattern=PERIOD_PATTERN)] = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 50,
) -> pages.Page[RunOut]:
    async with sm() as db:
        rows = await runs.list_runs(
            db,
            period=first_day(period) if period else None,
            published_only=not sees_unpublished(user),
            before_id=pages.decode(cursor),
            limit=limit,
        )
    return pages.page([RunOut.of(r) for r in rows], rows[-1].id if rows else None, limit)


async def readable_run(db: AsyncSession, run_id: int, user: User) -> ReconRun:
    """The run, or 404 when it does not exist or the user may not see it."""
    run = await runs.get_run(db, run_id, published_only=not sees_unpublished(user))
    if run is None:
        raise Problem(status.HTTP_404_NOT_FOUND, RUN_NOT_FOUND)
    return run


@router.get("/{run_id}", responses={404: {}})
async def get_run(
    run_id: int, sm: Sm, user: Annotated[User, Depends(require("runs:read"))]
) -> RunOut:
    async with sm() as db:
        return RunOut.of(await readable_run(db, run_id, user))


@router.post("/{run_id}/publish", responses={404: {}, 409: {}})
async def publish_run(
    run_id: int,
    sm: Sm,
    user: Annotated[User, Depends(require("runs:publish"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> RunOut:
    """Make the run its month's official one: the run published before it goes back to
    succeeded, and the month's period_kpi row is replaced by this run's."""
    async with sm.begin() as db:
        found = await db.scalar(select(ReconRun).where(ReconRun.id == run_id).with_for_update())
        before = None if found is None else audit.snapshot(found)
        try:
            run = await runs.publish(db, run_id, user.id, now)
        except runs.PublishRefused as exc:
            raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None
        if run is None:
            raise Problem(status.HTTP_404_NOT_FOUND, RUN_NOT_FOUND)
        await db.refresh(run)
        after = audit.snapshot(run)
        if before != after:  # publishing a published run again changes nothing
            await audit.record(
                db,
                actor_id=user.id,
                action="run.publish",
                entity="run",
                entity_id=run.id,
                before=before,
                after=after,
                origin=origin,
            )
        return RunOut.of(run)
