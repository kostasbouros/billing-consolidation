"""Billing periods (core.period)."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Period, ReconRun


async def list_periods(db: AsyncSession) -> list[Period]:
    return list(await db.scalars(select(Period).order_by(Period.period.desc())))


async def get_period(db: AsyncSession, day: date) -> Period | None:
    return await db.scalar(select(Period).where(Period.period == day))


async def hold_period(db: AsyncSession, day: date) -> Period | None:
    """The month, kept from being locked or deleted until the caller commits."""
    return await db.scalar(select(Period).where(Period.period == day).with_for_update(read=True))


async def open_period(db: AsyncSession, day: date) -> Period | None:
    """Open the period; None if it is already open."""
    period_id = await db.scalar(
        insert(Period)
        .values(period=day)
        .on_conflict_do_nothing(index_elements=["period"])
        .returning(Period.id)
    )
    return None if period_id is None else await db.get(Period, period_id)


class PeriodChangeRefused(Exception):
    """The month cannot be locked or unlocked; the message says why."""


async def _locked_period(db: AsyncSession, day: date) -> Period | None:
    return await db.scalar(select(Period).where(Period.period == day).with_for_update())


async def lock(db: AsyncSession, day: date, user_id: int, now: datetime) -> Period | None:
    """Lock a month that has a published run. None if the month is not open."""
    period = await _locked_period(db, day)
    if period is None:
        return None
    if period.status == "locked":
        raise PeriodChangeRefused(f"Period {day:%Y-%m} is already locked")
    published = await db.scalar(
        select(ReconRun.id).where(ReconRun.period == day, ReconRun.status == "published")
    )
    if published is None:
        raise PeriodChangeRefused(f"Period {day:%Y-%m} has no published run to lock")
    period.status, period.locked_by, period.locked_at = "locked", user_id, now
    return period


async def unlock(db: AsyncSession, day: date) -> Period | None:
    period = await _locked_period(db, day)
    if period is None:
        return None
    if period.status != "locked":
        raise PeriodChangeRefused(f"Period {day:%Y-%m} is not locked")
    period.status, period.locked_by, period.locked_at = "open", None, None
    return period
