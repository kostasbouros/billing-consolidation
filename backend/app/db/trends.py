"""The period_kpi series for the trend charts."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import PeriodKpi


async def series(db: AsyncSession, start: date | None, end: date | None) -> list[PeriodKpi]:
    query = select(PeriodKpi).order_by(PeriodKpi.period)
    if start is not None:
        query = query.where(PeriodKpi.period >= start)
    if end is not None:
        query = query.where(PeriodKpi.period <= end)
    return list(await db.scalars(query))
