"""Import batches, idempotency keys and settings, for the imports API."""

from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    AppUser,
    IdempotencyKey,
    ImportBatch,
    ImportIssue,
    ImportProfile,
    Job,
    Setting,
)


async def setting(db: AsyncSession, key: str) -> Any:
    return await db.scalar(select(Setting.value).where(Setting.key == key))


async def live_batches_by_sha(db: AsyncSession, shas: list[str]) -> dict[str, int]:
    """sha256 -> id of the batch that holds it and did not fail."""
    rows = await db.execute(
        select(ImportBatch.sha256, ImportBatch.id).where(
            ImportBatch.sha256.in_(shas), ImportBatch.status != "failed"
        )
    )
    return {sha: batch_id for sha, batch_id in rows}


async def idempotent_response(
    db: AsyncSession, user_id: int, endpoint: str, key: str
) -> IdempotencyKey | None:
    return await db.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.endpoint == endpoint,
            IdempotencyKey.key == key,
        )
    )


async def get_batch(db: AsyncSession, batch_id: int) -> ImportBatch | None:
    return await db.get(ImportBatch, batch_id)


async def list_batches(
    db: AsyncSession,
    *,
    period: date | None,
    source_type: str | None,
    status: str | None,
    before_id: int | None,
    limit: int,
) -> list[ImportBatch]:
    """Newest first. before_id is the cursor: the last id of the previous page."""
    query = select(ImportBatch).order_by(ImportBatch.id.desc()).limit(limit)
    if period is not None:
        query = query.where(ImportBatch.period == period)
    if source_type is not None:
        query = query.where(ImportBatch.source_type == source_type)
    if status is not None:
        query = query.where(ImportBatch.status == status)
    if before_id is not None:
        query = query.where(ImportBatch.id < before_id)
    return list(await db.scalars(query))


async def list_issues(
    db: AsyncSession, batch_id: int, *, after_id: int | None, limit: int
) -> list[ImportIssue]:
    """In the order they were found. after_id is the cursor."""
    query = (
        select(ImportIssue)
        .where(ImportIssue.batch_id == batch_id)
        .order_by(ImportIssue.id)
        .limit(limit)
    )
    if after_id is not None:
        query = query.where(ImportIssue.id > after_id)
    return list(await db.scalars(query))


async def get_job(db: AsyncSession, job_id: int) -> Job | None:
    return await db.get(Job, job_id)


async def get_profile(db: AsyncSession, source_type: str) -> ImportProfile | None:
    return await db.scalar(select(ImportProfile).where(ImportProfile.source_type == source_type))


async def user_names(db: AsyncSession, ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = await db.execute(select(AppUser.id, AppUser.display_name).where(AppUser.id.in_(ids)))
    return {i: name for i, name in rows}


async def lock_batch(db: AsyncSession, batch_id: int) -> ImportBatch | None:
    query = select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update()
    # As it is now, also if this session read it before the lock.
    return await db.scalar(query, execution_options={"populate_existing": True})
