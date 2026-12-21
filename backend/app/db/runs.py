"""Reconciliation runs (recon.recon_run): choosing their inputs, creating and reading them."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportBatch, ReconRun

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
