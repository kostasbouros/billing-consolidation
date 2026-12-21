import asyncio
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Period


async def _add_period(url: str, day: date) -> None:
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine).begin() as db:
            db.add(Period(period=day))
    finally:
        await engine.dispose()


def test_a_period_is_the_first_day_of_a_month(db_url: str) -> None:
    asyncio.run(_add_period(db_url, date(2026, 11, 1)))
    with pytest.raises(IntegrityError, match="ck_period_first_of_month"):
        asyncio.run(_add_period(db_url, date(2026, 11, 15)))


def test_a_period_is_opened_once(db_url: str) -> None:
    asyncio.run(_add_period(db_url, date(2026, 11, 1)))
    with pytest.raises(IntegrityError, match="uq_period_period"):
        asyncio.run(_add_period(db_url, date(2026, 11, 1)))
