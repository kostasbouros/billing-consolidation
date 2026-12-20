"""Billing periods (core.period)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Period


async def list_periods(db: AsyncSession) -> list[Period]:
    return list(await db.scalars(select(Period).order_by(Period.period.desc())))


async def get_period(db: AsyncSession, day: date) -> Period | None:
    return await db.scalar(select(Period).where(Period.period == day))


async def open_period(db: AsyncSession, day: date) -> Period | None:
    """Open the period; None if it is already open."""
    period_id = await db.scalar(
        insert(Period)
        .values(period=day)
        .on_conflict_do_nothing(index_elements=["period"])
        .returning(Period.id)
    )
    return None if period_id is None else await db.get(Period, period_id)
