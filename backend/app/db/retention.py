"""Retention job (plan section 8, Phase 8 spec): files and rows that name people are kept for
retention_months (24 by default), counted in whole billing months.

For every month before the cut-off it deletes the runs (their device, customer and finding rows
cascade), the import batches (their lines and issues cascade), the stored originals and the
exports of those runs. A unit listing a newer run still uses is kept. period_kpi keeps its
headline counts (they name nobody) with run_id cleared. Closed cases last changed before the
cut-off go with their notes and events; live cases stay, as they are still being worked. Marks set
by hand before the cut-off go once their device is in no run any more.
The audit log is never touched (append-only). Running it twice deletes nothing the second time.

It also deletes finished jobs of the periodic kinds (the folder import adds one every 5 minutes)
once they are JOB_DAYS old, and requests to the AI for dashboard widgets, which may name a customer,
after PROPOSAL_DAYS. This is housekeeping and is not audited.
"""

import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, union, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import audit, batches, marks
from app.db.jobs import Handler
from app.db.models import ImportBatch, Job, PeriodKpi, ReconRun, ReviewCase, ReviewCasePeriod
from app.db.proposals import PROPOSAL_JOB
from app.db.removal import (
    StoredFiles,
    delete_batches,
    delete_runs,
    delete_stored,
    export_jobs,
    export_names,
    stored_count,
)
from app.folder_import import FOLDER_IMPORT_JOB

log = logging.getLogger("app.retention")

RETENTION_JOB = "retention"
CLOSED_STATES = ("resolved", "approved_exception")
# Periodic jobs only: a summary keeps its text in its job, an export names its file in one.
PERIODIC_JOBS = (RETENTION_JOB, FOLDER_IMPORT_JOB)
JOB_DAYS = 30
# A request to the AI for widgets may name a customer, and nobody needs it after the answer.
PROPOSAL_DAYS = 2


def cutoff(now: datetime, *, months: int) -> date:
    """First day of the month `months` before now's month; months before it are purged."""
    index = now.year * 12 + now.month - 1 - months
    return date(index // 12, index % 12 + 1, 1)


async def _months(db: AsyncSession) -> int:
    return int(await batches.setting(db, "retention_months") or 24)


async def purge(
    sm: async_sessionmaker[AsyncSession], upload_dir: Path, *, now: datetime
) -> dict[str, int]:
    async with sm.begin() as db:
        before = cutoff(now, months=await _months(db))
        run_ids = list(await db.scalars(select(ReconRun.id).where(ReconRun.period < before)))
        in_use = union(
            select(ReconRun.unit_batch_id).where(
                ReconRun.period >= before, ReconRun.unit_batch_id.is_not(None)
            ),
            select(func.unnest(ReconRun.unit_batch_ids)).where(ReconRun.period >= before),
        )
        doomed = list(
            await db.execute(
                select(ImportBatch.id, ImportBatch.sha256, ImportBatch.original_filename).where(
                    ImportBatch.period < before, ImportBatch.id.not_in(in_use)
                )
            )
        )
        batch_ids = [b.id for b in doomed]
        files = StoredFiles(
            [(b.sha256, b.original_filename) for b in doomed],
            export_names(await export_jobs(db, run_ids)),
        )
        if run_ids:
            await db.execute(
                update(PeriodKpi).where(PeriodKpi.run_id.in_(run_ids)).values(run_id=None)
            )
        # A run's case links outlive it when a file is removed by hand; here they go too.
        await db.execute(delete(ReviewCasePeriod).where(ReviewCasePeriod.period < before))
        await delete_runs(db, run_ids)
        await delete_batches(db, batch_ids)
        cases = await db.execute(
            delete(ReviewCase)
            .where(ReviewCase.state.in_(CLOSED_STATES), ReviewCase.updated_at < before)
            .returning(ReviewCase.id)
        )
        case_count = len(cases.all())
        mark_count = await marks.purge(db, before)
        old_jobs = await db.execute(
            delete(Job)
            .where(
                Job.kind.in_(PERIODIC_JOBS),
                Job.status.in_(("succeeded", "failed")),
                Job.run_after < now - timedelta(days=JOB_DAYS),
            )
            .returning(Job.id)
        )
        job_count = len(old_jobs.all())
        await db.execute(
            delete(Job).where(
                Job.kind == PROPOSAL_JOB,
                Job.status != "running",  # one that was never answered goes too
                Job.run_after < now - timedelta(days=PROPOSAL_DAYS),
            )
        )
        stored = await stored_count(db, files)
        counts = {
            "batches": len(batch_ids),
            "runs": len(run_ids),
            "cases": case_count,
            "marks": mark_count,
            "files": 0,
        }
        if any(counts.values()):
            await audit.record(
                db,
                actor_id=None,
                action="retention.purge",
                entity="retention",
                after={**counts, "files": stored, "before": before.isoformat()},
            )
    # After the commit: a file deleted for a transaction that rolled back would be lost.
    counts["files"] = await delete_stored(sm, upload_dir, files)
    log.info(
        "retention: purged months before %s: %s; %d old periodic jobs",
        before.isoformat(),
        counts,
        job_count,
    )
    return counts


def retention_handler(upload_dir: Path) -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        return await purge(sm, upload_dir, now=datetime.fromisoformat(payload["now"]))

    return handle
