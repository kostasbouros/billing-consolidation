"""Import batches, idempotency keys and settings, for the imports API."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IdempotencyKey, ImportBatch, Setting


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
