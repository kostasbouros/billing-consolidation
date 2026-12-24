"""Reconciliation runs (recon.recon_run): choosing their inputs, creating and reading them."""

from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.cases import link_published_run
from app.db.models import ImportBatch, Period, PeriodKpi, ReconRun

RUN_JOB = "recon_run"
PUBLISHED = "published"
IN_PROGRESS = ("queued", "running")


@dataclass(frozen=True)
class Inputs:
    td_batch_ids: list[int]
    ax_batch_ids: list[int]
    unit_batch_id: int | None

    @property
    def missing(self) -> list[str]:
        """Sources with no ready batch, in the order of app.imports.profiles.Source."""
        return [
            name
            for name, present in (
                ("invoice_3dt", bool(self.td_batch_ids)),
                ("ax", bool(self.ax_batch_ids)),
                ("unit_listing", self.unit_batch_id is not None),
            )
            if not present
        ]


async def ready_inputs(db: AsyncSession, period: date) -> Inputs:
    """Every ready invoice and AX batch of the month, and its newest ready unit listing."""
    rows = await db.execute(
        select(ImportBatch.id, ImportBatch.source_type)
        .where(ImportBatch.period == period, ImportBatch.status == "ready")
        .order_by(ImportBatch.snapshot_at.desc().nulls_last(), ImportBatch.id.desc())
    )
    by_source: dict[str | None, list[int]] = {}
    for batch_id, source in rows:
        by_source.setdefault(source, []).append(batch_id)
    units = by_source.get("unit_listing", [])
    return Inputs(
        sorted(by_source.get("invoice_3dt", [])),
        sorted(by_source.get("ax", [])),
        units[0] if units else None,
    )


async def run_in_progress(db: AsyncSession, period: date) -> int | None:
    return await db.scalar(
        select(ReconRun.id).where(ReconRun.period == period, ReconRun.status.in_(IN_PROGRESS))
    )


async def get_run(db: AsyncSession, run_id: int, *, published_only: bool) -> ReconRun | None:
    run = await db.get(ReconRun, run_id)
    if run is None or (published_only and run.status != PUBLISHED):
        return None
    return run


async def hold(db: AsyncSession, run_id: int) -> bool:
    """Keep the run from being removed until the caller commits. False if it is already gone."""
    held = select(ReconRun.id).where(ReconRun.id == run_id).with_for_update(read=True)
    return await db.scalar(held) is not None


async def list_runs(
    db: AsyncSession,
    *,
    period: date | None,
    published_only: bool,
    before_id: int | None,
    limit: int,
) -> list[ReconRun]:
    """Newest first. before_id is the cursor: the last id of the previous page."""
    query = select(ReconRun).order_by(ReconRun.id.desc()).limit(limit)
    if period is not None:
        query = query.where(ReconRun.period == period)
    if published_only:
        query = query.where(ReconRun.status == PUBLISHED)
    if before_id is not None:
        query = query.where(ReconRun.id < before_id)
    return list(await db.scalars(query))


KPI_FIELDS = (
    "td_units",
    "ax_units",
    "matched",
    "td_only",
    "ax_only",
    "routes",
    "templates",
    "standby",
    "once",
    "name_matched",
    "ended_line_still_invoiced",
    "probable_swaps",
    "td_only_name_match",
    "ax_only_name_match",
    "td_only_silent_90d",
    "ax_vehicles_without_serial",
    "customers_ok",
    "customers_gap",
    "customers_routes",
    "match_pct",
)


class PublishRefused(Exception):
    """The run cannot be published; the message says why and names no cell values."""


async def publish(db: AsyncSession, run_id: int, user_id: int, now: datetime) -> ReconRun | None:
    """Make the run its month's published run and write the month's period_kpi row, in the
    caller's transaction. None if the run does not exist."""
    run = await db.scalar(select(ReconRun).where(ReconRun.id == run_id).with_for_update())
    if run is None:
        return None
    month = await db.scalar(select(Period).where(Period.period == run.period).with_for_update())
    if month is not None and month.status == "locked":
        raise PublishRefused(f"Period {run.period:%Y-%m} is locked")
    if run.status == PUBLISHED:
        return run
    if run.status != "succeeded":
        raise PublishRefused(f"Only a succeeded run can be published; this one is {run.status}")
    if not run.integrity_ok:
        raise PublishRefused("The run's integrity checks failed; it cannot be published")
    await db.execute(
        update(ReconRun)
        .where(ReconRun.period == run.period, ReconRun.status == PUBLISHED)
        .values(status="succeeded")
    )
    await db.flush()  # the unique index allows one published run per month
    run.status, run.published_by, run.published_at = PUBLISHED, user_id, now
    kpi = (run.totals or {}).get("kpi", {})
    await db.execute(delete(PeriodKpi).where(PeriodKpi.period == run.period))
    db.add(PeriodKpi(period=run.period, run_id=run.id, **{f: kpi.get(f) for f in KPI_FIELDS}))
    await db.flush()
    await link_published_run(db, run, user_id)
    return run
