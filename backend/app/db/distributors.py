"""3DTracking distributors (ADR 0017): the list people keep, and what a run stores per device."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine_inputs import newest_listings
from app.db.models import Distributor, ImportBatch, ReconRun, UnitSnapshotRow
from app.imports.invoice import InvoiceFile
from app.imports.units import UnitListing
from app.recon.distributors import device_distributors
from app.recon.engine import Reconciliation, company_key


class NameTaken(Exception):
    """Another distributor has this name, written the same or nearly so."""


async def every(db: AsyncSession) -> list[Distributor]:
    """By name. Removed ones too: past months and files may still show them."""
    return list(await db.scalars(select(Distributor).order_by(Distributor.name_key)))


async def file_names(db: AsyncSession) -> dict[int, str]:
    """The name of each by its id, for files; a removed one is marked, as on screen."""
    return {
        d.id: d.name if d.removed_at is None else f"{d.name} (removed)" for d in await every(db)
    }


async def regions(db: AsyncSession) -> dict[int, str]:
    """The region of each distributor that has one, by the distributor's id."""
    rows = await db.execute(
        select(Distributor.id, Distributor.region).where(Distributor.region.is_not(None))
    )
    return {distributor_id: region for distributor_id, region in rows if region is not None}


async def offered(db: AsyncSession, distributor_id: int) -> Distributor | None:
    """One that can still be chosen, kept as it is until the caller commits."""
    return await db.scalar(
        select(Distributor)
        .where(Distributor.id == distributor_id, Distributor.removed_at.is_(None))
        .with_for_update()
    )


async def _named(db: AsyncSession, name: str) -> Distributor | None:
    key = company_key(name)
    return await db.scalar(select(Distributor).where(Distributor.name_key == key))


async def _flush(db: AsyncSession, row: Distributor) -> None:
    try:
        await db.flush()
    except IntegrityError:  # the same name was saved a moment ago
        raise NameTaken from None
    await db.refresh(row)


async def add(db: AsyncSession, name: str) -> tuple[Distributor, bool]:
    """The new one, or the removed one of this name brought back (True)."""
    row = await _named(db, name)
    if row is not None and row.removed_at is None:
        raise NameTaken
    restored = row is not None
    if row is None:
        row = Distributor(name_key=company_key(name))
        db.add(row)
    row.name, row.removed_at = " ".join(name.split()), None
    await _flush(db, row)
    return row, restored


async def rename(db: AsyncSession, row: Distributor, name: str) -> None:
    other = await _named(db, name)
    if other is not None and other.id != row.id:
        raise NameTaken
    row.name, row.name_key = " ".join(name.split()), company_key(name)
    await _flush(db, row)


async def remove(db: AsyncSession, row: Distributor, now: datetime) -> bool:
    """Delete it, or hide it if a file or a run names it. Returns whether it was kept."""
    try:
        async with db.begin_nested():
            await db.delete(row)
    except IntegrityError:
        row = await db.get_one(Distributor, row.id, populate_existing=True)
        row.removed_at = now
        await db.flush()
        return True
    return False


async def of_run(
    db: AsyncSession,
    run: ReconRun,
    result: Reconciliation,
    invoices: Sequence[InvoiceFile],
    units: UnitListing,
) -> dict[str, int]:
    """Device key -> distributor, from what the run's files say now. `invoices` and `units` are
    the ones the result was made from."""
    b = ImportBatch
    ids = [*run.td_batch_ids, *run.unit_batch_ids]
    rows = await db.execute(
        select(b.id, b.distributor_id).where(b.id.in_(ids), b.distributor_id.is_not(None))
    )
    of_file = dict(rows.tuples().all())
    if not of_file:
        return {}
    listed: dict[str, int | None] = {}
    if any(batch_id in of_file for batch_id in run.unit_batch_ids):
        u = UnitSnapshotRow
        for batch_id in await newest_listings(db, list(run.unit_batch_ids)):
            keys = await db.scalars(
                select(u.device_key).where(u.batch_id == batch_id, u.device_key.is_not(None))
            )
            for key in keys:
                if key is not None:
                    listed.setdefault(key, of_file.get(batch_id))
    # invoices_from_batches gives one file per batch, in the order of their ids.
    of_invoice = [of_file.get(batch_id) for batch_id in sorted(run.td_batch_ids)]
    return device_distributors(result, list(zip(invoices, of_invoice, strict=True)), units, listed)
