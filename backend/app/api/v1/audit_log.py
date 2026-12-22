"""The audit log viewer (phase-5 spec): read-only, audit:read (Administrator, Auditor)."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_sm
from app.auth.deps import require
from app.db.models import AuditLog

router = APIRouter(prefix="/audit-log", tags=["audit"])
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]


class AuditEntry(BaseModel):
    id: int
    at: datetime
    actor_id: int | None
    action: str
    entity: str
    entity_id: str | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    ip: str | None
    user_agent: str | None

    @classmethod
    def of(cls, r: AuditLog) -> "AuditEntry":
        return cls(
            id=r.id,
            at=r.at,
            actor_id=r.actor_id,
            action=r.action,
            entity=r.entity,
            entity_id=r.entity_id,
            before=r.before,
            after=r.after,
            ip=None if r.ip is None else str(r.ip),
            user_agent=r.user_agent,
        )


@router.get("", dependencies=[Depends(require("audit:read"))], responses={422: {}})
async def list_audit_log(
    sm: Sm,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    action: Annotated[str | None, Query(max_length=100)] = None,
    entity: Annotated[str | None, Query(max_length=100)] = None,
    since: Annotated[datetime | None, Query(description="From this time, inclusive")] = None,
    until: Annotated[datetime | None, Query(description="Up to this time, exclusive")] = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 50,
) -> pages.Page[AuditEntry]:
    """Newest first. Rows are never changed or removed, so a cursor stays valid."""
    query = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    before_id = pages.decode(cursor)
    if before_id is not None:
        query = query.where(AuditLog.id < before_id)
    if actor_id is not None:
        query = query.where(AuditLog.actor_id == actor_id)
    if action is not None:
        query = query.where(AuditLog.action == action)
    if entity is not None:
        query = query.where(AuditLog.entity == entity)
    if since is not None:
        query = query.where(AuditLog.at >= since)
    if until is not None:
        query = query.where(AuditLog.at < until)
    async with sm() as db:
        rows = list(await db.scalars(query))
    return pages.page([AuditEntry.of(r) for r in rows], rows[-1].id if rows else None, limit)
