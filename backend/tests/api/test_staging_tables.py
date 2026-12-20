import asyncio
from datetime import date

import pytest
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import ImportBatch, Period

SHA = "a" * 64


async def _batches(url: str, statuses: list[str]) -> None:
    """Insert one batch per status, all with the same SHA-256, each in its own transaction."""
    engine = create_async_engine(url)
    sm = async_sessionmaker(engine)
    try:
        async with sm.begin() as db:
            db.add(Period(period=date(2026, 11, 1)))
        for status in statuses:
            async with sm.begin() as db:
                batch = ImportBatch(
                    period=date(2026, 11, 1),
                    original_filename="f.xlsx",
                    sha256=SHA,
                    size_bytes=1,
                )
                db.add(batch)
                await db.flush()
                await db.execute(
                    update(ImportBatch).where(ImportBatch.id == batch.id).values(status=status)
                )
    finally:
        await engine.dispose()


def test_the_same_file_cannot_be_imported_twice(db_url: str) -> None:
    with pytest.raises(IntegrityError, match="uq_import_batch_sha256_not_failed"):
        asyncio.run(_batches(db_url, ["ready", "uploaded"]))


def test_a_failed_file_can_be_uploaded_again(db_url: str) -> None:
    asyncio.run(_batches(db_url, ["failed", "uploaded"]))
