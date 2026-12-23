"""Customer mappings (plan 6.4, phase-7 spec): read with mappings:read, change with
mappings:edit.

GET /customer-aliases lists the confirmed mappings; GET /customer-aliases/unmapped is the queue
from the latest published run. A bulk change is all or nothing; its audit row holds only how
many mappings were confirmed and cleared, never a company or customer name.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit
from app.db import mappings as repo

router = APIRouter(prefix="/customer-aliases", tags=["mappings"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("mappings:read"))]
Editor = Annotated[User, Depends(require("mappings:edit"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
BULK_MAX = 500


class SuggestionOut(BaseModel):
    ax_billing_code: str
    name: str | None
    shared_vehicles: int
    similarity: float


class QueuedOut(BaseModel):
    company: str
    devices: int
    suggestions: list[SuggestionOut]


class ConfirmedOut(BaseModel):
    company: str
    ax_billing_code: str | None
    customer_name: str
    confirmed_by: int | None
    confirmed_by_name: str | None


class MappingIn(BaseModel):
    company: str = Field(min_length=1, max_length=300)
    ax_billing_code: str | None = Field(
        min_length=1, max_length=50, description="null clears the mapping"
    )


class MappingBulkIn(BaseModel):
    items: list[MappingIn] = Field(min_length=1, max_length=BULK_MAX)


class MappingBulkOut(BaseModel):
    confirmed: int
    cleared: int


@router.get("")
async def list_confirmed(
    sm: Sm, _: Reader, cursor: pages.Cursor = None, limit: pages.Limit = 200
) -> pages.Page[ConfirmedOut]:
    async with sm() as db:
        rows = await repo.confirmed(db, after_id=pages.decode(cursor), limit=limit)
    items = [
        ConfirmedOut(
            company=r.company,
            ax_billing_code=r.ax_billing_code,
            customer_name=r.customer_name,
            confirmed_by=r.confirmed_by,
            confirmed_by_name=r.confirmed_by_name,
        )
        for r in rows
    ]
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get("/unmapped")
async def list_unmapped(
    sm: Sm, _: Reader, cursor: pages.Cursor = None, limit: pages.Limit = 50
) -> pages.Page[QueuedOut]:
    offset = pages.decode(cursor) or 0
    async with sm() as db:
        run_id = await repo.latest_published_run(db)
        rows = [] if run_id is None else await repo.queue(db, run_id, offset=offset, limit=limit)
    items = [
        QueuedOut(
            company=q.company,
            devices=q.devices,
            suggestions=[SuggestionOut(**s.__dict__) for s in q.suggestions],
        )
        for q in rows
    ]
    # shortcut: the cursor is an offset into the sorted queue; fine while the queue is
    # computed per request from one published run.
    return pages.page(items, offset + len(items), limit)


@router.post("/bulk", responses={422: {}})
async def bulk_change(body: MappingBulkIn, sm: Sm, user: Editor, origin: Origin) -> MappingBulkOut:
    async with sm.begin() as db:
        try:
            confirmed, cleared = await repo.apply(
                db, [(i.company, i.ax_billing_code) for i in body.items], user.id
            )
        except repo.UnknownCode as exc:
            raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
        await audit.record(
            db,
            actor_id=user.id,
            action="mapping.bulk",
            entity="customer_alias",
            after={"confirmed": confirmed, "cleared": cleared},
            origin=origin,
        )
    return MappingBulkOut(confirmed=confirmed, cleared=cleared)
