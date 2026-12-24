"""Monthly AI summary (Phase 10 spec, ADR 0007): the facts sent, the job, the latest text.

Only counts leave the portal: the month's period_kpi row, last month's, and the review cases
by state. No device keys, SIMs, plates, customer codes or names, and no note text. The job's
result keeps the text, the model and the facts that were sent, so anyone can see what the
provider was given. A month is summarised only once it has a published run.
"""

import json
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_providers import Provider
from app.db.jobs import Handler, PermanentJobError
from app.db.models import Job, PeriodKpi, ReconRun, ReviewCase

SUMMARY_JOB = "ai_summary"
KPI_SKIP = {"id", "created_at", "updated_at", "run_id", "period"}
LIVE = ("open", "investigating")


def _month(day: date) -> str:
    return day.strftime("%Y-%m")


def _previous(day: date) -> date:
    return date(day.year - (day.month == 1), (day.month - 2) % 12 + 1, 1)


def _kpis(row: PeriodKpi | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for column in row.__mapper__.column_attrs:
        value = getattr(row, column.key)
        if column.key not in KPI_SKIP and value is not None:
            out[column.key] = float(value) if isinstance(value, Decimal) else value
    # The columns keep the old file's meaning, where matched is by ID only. The dashboard's is by
    # ID or vehicle, so that is what is sent as matched, or nothing if the month lacks one of them.
    by_id, by_vehicle = out.pop("matched", None), out.pop("name_matched", None)
    if by_id is not None:
        out["matched_by_id"] = by_id
        if by_vehicle is not None:
            out["matched"] = by_id + by_vehicle
    return out


async def published_run(db: AsyncSession, day: date) -> int | None:
    """The id of the month's published run, if it has one."""
    return await db.scalar(
        select(ReconRun.id).where(ReconRun.period == day, ReconRun.status == "published")
    )


async def is_published(db: AsyncSession, day: date) -> bool:
    return await published_run(db, day) is not None


async def facts(db: AsyncSession, day: date) -> dict[str, Any]:
    previous = _previous(day)
    kpi = await db.scalar(select(PeriodKpi).where(PeriodKpi.period == day))
    before = await db.scalar(select(PeriodKpi).where(PeriodKpi.period == previous))
    by_state = dict(
        (state, n)
        for state, n in await db.execute(
            select(ReviewCase.state, func.count()).group_by(ReviewCase.state)
        )
    )
    opened = await db.scalar(select(func.count()).where(ReviewCase.opened_in_period == day))
    overdue = await db.scalar(
        select(func.count()).where(ReviewCase.state.in_(LIVE), ReviewCase.due_date < day)
    )
    return {
        "period": _month(day),
        "kpis": _kpis(kpi),
        "previous": None if before is None else {"period": _month(previous), "kpis": _kpis(before)},
        "cases": {
            "by_state": dict(sorted(by_state.items())),
            "opened_this_month": opened,
            "overdue_at_month_start": overdue,
        },
    }


def summary_handler(provider: Provider) -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        day = date.fromisoformat(payload["period"] + "-01")
        async with sm() as db:
            run_id = await published_run(db, day)
            if run_id is None:
                raise PermanentJobError(f"{payload['period']} has no published run")
            sent = await facts(db, day)
        text = await provider.summarize(json.dumps(sent, sort_keys=True), payload["lang"])
        return {
            "text": text,
            "model": provider.model,
            "lang": payload["lang"],
            "facts": sent,
            "run_id": run_id,
        }

    return handle


async def latest(db: AsyncSession, period: str) -> tuple[Job | None, bool, str | None]:
    """The newest succeeded summary of the month, whether one is being written, and why the
    newest attempt failed if it did (job errors name no data)."""
    of_month = (Job.kind == SUMMARY_JOB, Job.payload["period"].astext == period)
    done = await db.scalar(
        select(Job).where(*of_month, Job.status == "succeeded").order_by(Job.id.desc()).limit(1)
    )
    pending = await db.scalar(
        select(Job.id).where(*of_month, Job.status.in_(("queued", "running"))).limit(1)
    )
    newest = await db.scalar(select(Job).where(*of_month).order_by(Job.id.desc()).limit(1))
    error = newest.last_error if newest is not None and newest.status == "failed" else None
    return done, pending is not None, error
