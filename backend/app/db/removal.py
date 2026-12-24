"""Removing a file or a whole month (ADR 0009), and the deletion steps retention shares.

Removing a file also removes every run that used it, because its results could no longer be
explained. With a month's published run go its period_kpi row and AI summary. Review cases, marks,
mappings, rules and the audit log stay: a case's link to the month keeps its row with run_id NULL
until a new run of the month is published (app.db.cases.link_published_run).

Refused while any month it touches is locked, or has an import, run or export at work. Stored
files are deleted only after the commit: deleted before it, a rollback would have lost them.
"""

import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy import BigInteger, ColumnElement, and_, cast, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import audit
from app.db.exports import EXPORT_JOB, export_dir
from app.db.imports import IMPORT_JOB, stored_path
from app.db.models import ImportBatch, Job, Period, PeriodKpi, ReconRun, ReviewCasePeriod
from app.db.runs import PUBLISHED, RUN_JOB
from app.db.summary import SUMMARY_JOB

log = logging.getLogger("app.removal")

STORED_FILES_LOCK = func.hashtext("stored_files")


class RemovalRefused(Exception):
    """The month is locked or busy; the message says which and why."""


@dataclass(frozen=True)
class Impact:
    """What a removal takes, and the review cases it leaves waiting for new data."""

    files: int
    runs: int
    exports: int
    cases: int
    unpublished: list[date]  # months left with no published results
    trends: list[date]  # months whose figures leave the trend chart


@dataclass(frozen=True)
class StoredFiles:
    """Files whose rows are gone: uploads as (sha256, file name), exports by name."""

    uploads: list[tuple[str, str]] = field(default_factory=list)
    exports: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class _Plan:
    batches: list[ImportBatch]
    runs: list[ReconRun]
    export_jobs: list[Job]
    impact: Impact


# --- shared with retention ---------------------------------------------------------------------


async def export_jobs(db: AsyncSession, run_ids: Collection[int]) -> list[Job]:
    if not run_ids:
        return []
    of_runs = cast(Job.payload["run_id"].astext, BigInteger).in_(run_ids)
    return list(await db.scalars(select(Job).where(Job.kind == EXPORT_JOB, of_runs)))


def export_names(jobs: Sequence[Job]) -> list[str]:
    return [f"{j.payload['file']}.{j.payload['format']}" for j in jobs]


async def delete_runs(db: AsyncSession, run_ids: Collection[int]) -> None:
    """The runs with their device, customer, finding and overdue rows (cascade)."""
    if run_ids:
        await db.execute(delete(ReconRun).where(ReconRun.id.in_(run_ids)))


async def delete_batches(db: AsyncSession, batch_ids: Collection[int]) -> None:
    """The batches with their lines and issues (cascade); a file one of them replaced stays
    replaced."""
    if not batch_ids:
        return
    await db.execute(
        update(ImportBatch)
        .where(ImportBatch.superseded_by.in_(batch_ids), ImportBatch.id.not_in(batch_ids))
        .values(superseded_by=None)
    )
    await db.execute(delete(ImportBatch).where(ImportBatch.id.in_(batch_ids)))


async def hold_stored_files(db: AsyncSession) -> None:
    """Taken by an upload until it commits, so delete_stored cannot take away the bytes that it
    found already stored."""
    await db.execute(select(func.pg_advisory_xact_lock_shared(STORED_FILES_LOCK)))


async def _held(db: AsyncSession, files: StoredFiles) -> set[str]:
    """Which uploads another batch still holds: a failed copy, or the same file sent again."""
    shas = [sha for sha, _ in files.uploads]
    return set(await db.scalars(select(ImportBatch.sha256).where(ImportBatch.sha256.in_(shas))))


async def stored_count(db: AsyncSession, files: StoredFiles) -> int:
    """How many files delete_stored will be asked to delete, once the batches are gone."""
    held = await _held(db, files)
    return len({sha for sha, _ in files.uploads} - held) + len(files.exports)


def _unlink(paths: Sequence[Path]) -> int:
    deleted = 0
    for path in paths:
        try:
            path.chmod(0o600)  # stored read-only
            path.unlink()
            deleted += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            log.error("removal: a stored file could not be deleted (%s)", type(exc).__name__)
    return deleted


async def delete_stored(
    sm: async_sessionmaker[AsyncSession], upload_dir: Path, files: StoredFiles
) -> int:
    """After the commit. An upload another batch still holds is kept."""
    async with sm.begin() as db:
        await db.execute(select(func.pg_advisory_xact_lock(STORED_FILES_LOCK)))
        held = await _held(db, files)
        paths = [stored_path(upload_dir, s, n) for s, n in files.uploads if s not in held]
        paths += [export_dir(upload_dir) / name for name in files.exports]
        return await asyncio.to_thread(_unlink, paths)


# --- removing by hand --------------------------------------------------------------------------


async def _using(db: AsyncSession, batch_ids: list[int], period: date | None) -> list[ReconRun]:
    """The month's runs, and every run that read one of the batches."""
    uses: list[ColumnElement[bool]] = [
        ReconRun.td_batch_ids.overlap(batch_ids),
        ReconRun.ax_batch_ids.overlap(batch_ids),
        ReconRun.unit_batch_id.in_(batch_ids),
        ReconRun.unit_batch_ids.overlap(batch_ids),
    ]
    if period is not None:
        uses.append(ReconRun.period == period)
    return list(await db.scalars(select(ReconRun).where(or_(*uses)).order_by(ReconRun.id)))


async def _check(db: AsyncSession, months: set[date]) -> None:
    locked = await db.scalar(
        select(func.min(Period.period)).where(Period.period.in_(months), Period.status == "locked")
    )
    if locked is not None:
        raise RemovalRefused(
            f"Period {locked:%Y-%m} is locked; an Administrator must unlock it first"
        )
    batches = select(ImportBatch.id).where(ImportBatch.period.in_(months))
    runs = select(ReconRun.id).where(ReconRun.period.in_(months))
    batch_id = cast(Job.payload["batch_id"].astext, BigInteger)
    run_id = cast(Job.payload["run_id"].astext, BigInteger)
    busy = await db.scalar(
        select(Job.kind)
        .where(
            Job.status.in_(("queued", "running")),
            or_(
                and_(Job.kind == IMPORT_JOB, batch_id.in_(batches)),
                and_(Job.kind.in_((RUN_JOB, EXPORT_JOB)), run_id.in_(runs)),
            ),
        )
        .limit(1)
    )
    if busy is not None:
        what = {IMPORT_JOB: "An import", RUN_JOB: "A run"}.get(busy, "An export")
        raise RemovalRefused(f"{what} of this month is still at work. Wait for it, then try again")


async def _plan(db: AsyncSession, batches: list[ImportBatch], period: date | None) -> _Plan:
    """What goes, after checking that it may."""
    runs = await _using(db, [b.id for b in batches], period)
    months = {b.period for b in batches} | {r.period for r in runs}
    if period is not None:
        months.add(period)
    await _check(db, months)
    run_ids = [r.id for r in runs]
    jobs = await export_jobs(db, run_ids)
    unpublished = sorted({r.period for r in runs if r.status == PUBLISHED})
    trends = await db.scalars(
        select(PeriodKpi.period)
        .where(or_(PeriodKpi.run_id.in_(run_ids), PeriodKpi.period == period))
        .order_by(PeriodKpi.period)
    )
    cases = await db.scalar(
        select(func.count(ReviewCasePeriod.case_id.distinct())).where(
            ReviewCasePeriod.run_id.in_(run_ids)
        )
    )
    impact = Impact(
        files=len(batches),
        runs=len(runs),
        exports=len(jobs),
        cases=int(cases or 0),
        unpublished=unpublished,
        trends=list(trends),
    )
    return _Plan(batches, runs, jobs, impact)


async def _month_batches(db: AsyncSession, period: date) -> list[ImportBatch]:
    query = select(ImportBatch).where(ImportBatch.period == period).order_by(ImportBatch.id)
    return list(await db.scalars(query))


async def batch_impact(db: AsyncSession, batch: ImportBatch) -> Impact:
    return (await _plan(db, [batch], None)).impact


async def period_impact(db: AsyncSession, period: date) -> Impact:
    return (await _plan(db, await _month_batches(db, period), period)).impact


async def _locked_plan(db: AsyncSession, batches: list[ImportBatch], period: date | None) -> _Plan:
    """The plan again, once nothing it rests on can change. Runs are locked before months, as
    publishing does, so the two never wait for each other. The first plan refuses a busy month at
    once: a running run holds its row until it ends."""
    plan = await _plan(db, batches, period)
    run_ids = [r.id for r in plan.runs]
    months = {b.period for b in batches} | {r.period for r in plan.runs}
    if period is not None:
        months.add(period)
    await db.execute(
        select(ReconRun.id).where(ReconRun.id.in_(run_ids)).order_by(ReconRun.id).with_for_update()
    )
    await db.execute(
        select(Period.id).where(Period.period.in_(months)).order_by(Period.id).with_for_update()
    )
    batch_ids = [b.id for b in batches]
    await db.execute(
        select(ImportBatch.id)
        .where(ImportBatch.id.in_(batch_ids))
        .order_by(ImportBatch.id)
        .with_for_update()
    )
    db.expire_all()
    if period is not None:
        batches = await _month_batches(db, period)  # one may have been uploaded meanwhile
    else:
        batches = list(await db.scalars(select(ImportBatch).where(ImportBatch.id.in_(batch_ids))))
    return await _plan(db, batches, period)


async def _delete(
    db: AsyncSession, plan: _Plan, period: date | None, actor_id: int, origin: audit.Origin
) -> StoredFiles:
    run_ids = [r.id for r in plan.runs]
    counts = {"runs": plan.impact.runs, "exports": plan.impact.exports, "cases": plan.impact.cases}
    files = StoredFiles(
        [(b.sha256, b.original_filename) for b in plan.batches], export_names(plan.export_jobs)
    )
    for batch in plan.batches:
        await audit.record(
            db,
            actor_id=actor_id,
            action="import.remove",
            entity="import_batch",
            entity_id=batch.id,
            before=audit.snapshot(batch),
            # A deleted month's counts are on its own row.
            after=counts if period is None else None,
            origin=origin,
        )
    gone = set(plan.impact.unpublished) | ({period} if period is not None else set())
    summaries = and_(
        Job.kind == SUMMARY_JOB,
        Job.payload["period"].astext.in_([f"{m:%Y-%m}" for m in gone]),
    )
    await db.execute(
        delete(Job).where(or_(Job.id.in_([j.id for j in plan.export_jobs]), summaries))
    )
    await db.execute(
        delete(PeriodKpi).where(or_(PeriodKpi.run_id.in_(run_ids), PeriodKpi.period == period))
    )
    await delete_runs(db, run_ids)
    await delete_batches(db, [b.id for b in plan.batches])
    return files


async def remove_batch(
    db: AsyncSession, batch: ImportBatch, actor_id: int, origin: audit.Origin
) -> tuple[Impact, StoredFiles]:
    """Remove one file, in the caller's transaction; delete_stored takes the files afterwards."""
    plan = await _locked_plan(db, [batch], None)
    return plan.impact, await _delete(db, plan, None, actor_id, origin)


async def remove_period(
    db: AsyncSession, month: Period, actor_id: int, origin: audit.Origin
) -> tuple[Impact, StoredFiles]:
    """Delete the month itself and everything in it, in the caller's transaction."""
    period = month.period
    plan = await _locked_plan(db, await _month_batches(db, period), period)
    files = await _delete(db, plan, period, actor_id, origin)
    await db.refresh(month)
    impact = plan.impact
    await audit.record(
        db,
        actor_id=actor_id,
        action="period.delete",
        entity="period",
        entity_id=month.id,
        before=audit.snapshot(month),
        after={
            "files": impact.files,
            "runs": impact.runs,
            "exports": impact.exports,
            "cases": impact.cases,
        },
        origin=origin,
    )
    await db.execute(delete(Period).where(Period.id == month.id))
    return impact, files
