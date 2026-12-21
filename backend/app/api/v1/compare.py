"""Run-to-run compare (GET /runs/{id}/compare/{other_id}) and device history (plan 6.3).

Compare reads as "from other_id to id": other_id is the base, usually the earlier month.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.pages import MAX_LIMIT, Limit, Page
from app.api.v1.results import OutcomeName
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.db import compare
from app.imports.keys import device_key

router = APIRouter(tags=["results"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("runs:read"))]
Side = OutcomeName | Literal["absent"]


class DeviceMove(BaseModel):
    from_outcome: str
    to_outcome: str
    devices: int


class CustomerMove(BaseModel):
    customer_key: str
    customer_from_ax: bool
    from_gap: int | None
    to_gap: int | None
    change: int


class CompareOut(BaseModel):
    devices: list[DeviceMove]
    customers: list[CustomerMove]


class MovedDevice(BaseModel):
    device_key: str


class HistoryOut(BaseModel):
    period: str
    run_id: int
    outcome: str
    customer_key: str
    unit_status: str | None


async def _both(db: AsyncSession, run_id: int, other_id: int, user: User) -> None:
    await readable_run(db, run_id, user)
    await readable_run(db, other_id, user)


@router.get("/runs/{run_id}/compare/{other_id}", responses={404: {}})
async def compare_runs(run_id: int, other_id: int, sm: Sm, user: Reader) -> CompareOut:
    """Devices whose outcome changed from run other_id to run run_id ('absent': not in
    that run), and customers whose gap (unexplained - ax_only) changed."""
    async with sm() as db:
        await _both(db, run_id, other_id, user)
        moves = await compare.device_moves(db, other_id, run_id)
        gaps = await compare.customer_moves(db, other_id, run_id)
    return CompareOut(
        devices=[DeviceMove(from_outcome=f, to_outcome=t, devices=n) for f, t, n in moves],
        customers=[
            CustomerMove(
                customer_key=g.customer_key,
                customer_from_ax=g.customer_from_ax,
                from_gap=g.from_gap,
                to_gap=g.to_gap,
                change=g.change,
            )
            for g in gaps
        ],
    )


@router.get("/runs/{run_id}/compare/{other_id}/devices", responses={404: {}})
async def compare_devices(
    run_id: int,
    other_id: int,
    from_outcome: Side,
    to_outcome: Side,
    sm: Sm,
    user: Reader,
    cursor: Annotated[str | None, Query(description="next_cursor of the previous page")] = None,
    limit: Limit = MAX_LIMIT,
) -> Page[MovedDevice]:
    """The devices of one transition, in device key order."""
    async with sm() as db:
        await _both(db, run_id, other_id, user)
        keys = await compare.devices_moved(
            db, other_id, run_id, from_outcome, to_outcome, after_key=cursor, limit=limit
        )
    return Page(
        items=[MovedDevice(device_key=k) for k in keys],
        next_cursor=keys[-1] if len(keys) == limit else None,
    )


@router.get("/devices/{key}/history")
async def device_history(key: str, sm: Sm, _: Reader) -> list[HistoryOut]:
    """One device in every published run, in month order. The key is normalised like the
    engine's (trimmed, upper-cased, whitespace removed). Published runs only, for everyone."""
    async with sm() as db:
        points = await compare.device_history(db, device_key(key))
    return [
        HistoryOut(
            period=p.period.strftime("%Y-%m"),
            run_id=p.run_id,
            outcome=p.outcome,
            customer_key=p.customer_key,
            unit_status=p.unit_status,
        )
        for p in points
    ]
