"""Movement between two runs, and one device across published runs."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import Subquery, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CustomerResult, DeviceResult, ReconRun

ABSENT = "absent"  # the device or customer is not in that run


def _moves(from_run: int, to_run: int) -> Subquery:
    """device_key, from_outcome, to_outcome of every device whose outcome changed."""
    a = select(DeviceResult.device_key, DeviceResult.outcome).where(DeviceResult.run_id == from_run)
    b = select(DeviceResult.device_key, DeviceResult.outcome).where(DeviceResult.run_id == to_run)
    sa, sb = a.subquery("a"), b.subquery("b")
    key = func.coalesce(sa.c.device_key, sb.c.device_key).label("device_key")
    fo = func.coalesce(sa.c.outcome, literal(ABSENT)).label("from_outcome")
    to = func.coalesce(sb.c.outcome, literal(ABSENT)).label("to_outcome")
    joined = sa.join(sb, sa.c.device_key == sb.c.device_key, full=True)
    return select(key, fo, to).select_from(joined).where(fo != to).subquery("moves")


async def device_moves(db: AsyncSession, from_run: int, to_run: int) -> list[tuple[str, str, int]]:
    """(from outcome, to outcome, devices) for every transition that changes the outcome."""
    m = _moves(from_run, to_run).c
    rows = await db.execute(
        select(m.from_outcome, m.to_outcome, func.count())
        .group_by(m.from_outcome, m.to_outcome)
        .order_by(func.count().desc(), m.from_outcome, m.to_outcome)
    )
    return [(f, t, n) for f, t, n in rows]


async def devices_moved(
    db: AsyncSession,
    from_run: int,
    to_run: int,
    from_outcome: str,
    to_outcome: str,
    *,
    after_key: str | None,
    limit: int,
) -> list[str]:
    """Device keys of one transition, in key order; after_key is the cursor."""
    m = _moves(from_run, to_run).c
    query = (
        select(m.device_key)
        .where(m.from_outcome == from_outcome, m.to_outcome == to_outcome)
        .order_by(m.device_key)
        .limit(limit)
    )
    if after_key is not None:
        query = query.where(m.device_key > after_key)
    return list(await db.scalars(query))


@dataclass(frozen=True)
class GapMove:
    customer_key: str
    customer_from_ax: bool
    from_gap: int | None
    to_gap: int | None

    @property
    def change(self) -> int:
        return (self.to_gap or 0) - (self.from_gap or 0)


async def customer_moves(db: AsyncSession, from_run: int, to_run: int) -> list[GapMove]:
    """Customers whose gap changed, largest change first; a missing customer has gap None."""
    c = CustomerResult
    cols = (c.customer_key, c.customer_from_ax, c.gap)
    sa = select(*cols).where(c.run_id == from_run).subquery("a")
    sb = select(*cols).where(c.run_id == to_run).subquery("b")
    joined = sa.join(
        sb,
        (sa.c.customer_key == sb.c.customer_key) & (sa.c.customer_from_ax == sb.c.customer_from_ax),
        full=True,
    )
    rows = await db.execute(
        select(
            func.coalesce(sa.c.customer_key, sb.c.customer_key),
            func.coalesce(sa.c.customer_from_ax, sb.c.customer_from_ax),
            sa.c.gap,
            sb.c.gap,
        )
        .select_from(joined)
        .where(func.coalesce(sb.c.gap, 0) != func.coalesce(sa.c.gap, 0))
    )
    moves = [GapMove(k, ax, f, t) for k, ax, f, t in rows]
    return sorted(moves, key=lambda m: (-abs(m.change), m.customer_key))


@dataclass(frozen=True)
class HistoryPoint:
    period: date
    run_id: int
    outcome: str
    customer_key: str
    unit_status: str | None


async def device_history(db: AsyncSession, device_key: str) -> list[HistoryPoint]:
    """The device in every published run, in month order."""
    d = DeviceResult
    rows = await db.execute(
        select(ReconRun.period, ReconRun.id, d.outcome, d.customer_key, d.unit_status)
        .join(ReconRun, ReconRun.id == d.run_id)
        .where(d.device_key == device_key, ReconRun.status == "published")
        .order_by(ReconRun.period)
    )
    return [HistoryPoint(*row) for row in rows]
