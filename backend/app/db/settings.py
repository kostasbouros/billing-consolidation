"""Stored settings (core.setting). A key missing from the table reads as its catalogue default."""

import hashlib
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Setting
from app.settings_catalog import CATALOGUE


async def values(db: AsyncSession, keys: list[str]) -> dict[str, Any]:
    rows = dict(
        (await db.execute(select(Setting.key, Setting.value).where(Setting.key.in_(keys)))).all()
    )
    return {k: rows.get(k, CATALOGUE[k].default) for k in keys}


async def all_settings(db: AsyncSession) -> list[Setting]:
    return list(await db.scalars(select(Setting).order_by(Setting.key)))


async def get(db: AsyncSession, key: str, *, for_update: bool = False) -> Setting | None:
    query = select(Setting).where(Setting.key == key)
    return await db.scalar(query.with_for_update() if for_update else query)


def etag(row: Setting) -> str:
    """Changes whenever the value is written, so a stale If-Match is caught."""
    seen = json.dumps([row.value, row.updated_at.isoformat()], sort_keys=True)
    return '"' + hashlib.sha256(seen.encode()).hexdigest()[:20] + '"'
