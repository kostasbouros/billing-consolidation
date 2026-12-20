import asyncio
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Period, ReconRun

NOV = date(2026, 11, 1)


async def _runs(url: str, statuses: list[str]) -> None:
    engine = create_async_engine(url)
    sm = async_sessionmaker(engine)
    try:
        async with sm.begin() as db:
            db.add(Period(period=NOV))
        async with sm.begin() as db:
            db.add_all(ReconRun(period=NOV, status=s, engine_version="test") for s in statuses)
    finally:
        await engine.dispose()


def test_a_period_has_at_most_one_published_run(db_url: str) -> None:
    with pytest.raises(IntegrityError, match="uq_recon_run_period_published"):
        asyncio.run(_runs(db_url, ["published", "published"]))


def test_a_period_may_have_many_unpublished_runs(db_url: str) -> None:
    asyncio.run(_runs(db_url, ["published", "succeeded", "failed"]))
