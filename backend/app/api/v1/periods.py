from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, periods
from app.db.models import Period

router = APIRouter(prefix="/periods", tags=["periods"])

PERIOD_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
From = Annotated[audit.Origin, Depends(get_origin)]


class PeriodIn(BaseModel):
    period: str = Field(pattern=PERIOD_PATTERN, examples=["2026-11"])


class PeriodOut(BaseModel):
    period: str
    status: str

    @classmethod
    def of(cls, row: Period) -> "PeriodOut":
        return cls(period=row.period.strftime("%Y-%m"), status=row.status)


def first_day(period: str) -> date:
    return date(int(period[:4]), int(period[5:7]), 1)


@router.get("", dependencies=[Depends(require("periods:read"))])
async def list_periods(sm: Sm) -> list[PeriodOut]:
    async with sm() as db:
        return [PeriodOut.of(p) for p in await periods.list_periods(db)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "The period is already open"}},
)
async def open_period(
    body: PeriodIn,
    sm: Sm,
    user: Annotated[User, Depends(require("periods:create"))],
    origin: From,
) -> PeriodOut:
    async with sm.begin() as db:
        row = await periods.open_period(db, first_day(body.period))
        if row is None:
            raise Problem(status.HTTP_409_CONFLICT, f"Period {body.period} is already open")
        await audit.record(
            db,
            actor_id=user.id,
            action="period.open",
            entity="period",
            entity_id=row.id,
            after=audit.snapshot(row),
            origin=origin,
        )
        return PeriodOut.of(row)


PeriodPath = Annotated[str, Path(pattern=PERIOD_PATTERN, examples=["2026-11"])]


async def _change(
    sm: async_sessionmaker[AsyncSession],
    period: str,
    change: Any,
    *,
    user: User,
    action: str,
    origin: audit.Origin,
) -> PeriodOut:
    async with sm.begin() as db:
        day = first_day(period)
        found = await periods.get_period(db, day)
        before = None if found is None else audit.snapshot(found)
        try:
            row = await change(db, day)
        except periods.PeriodChangeRefused as exc:
            raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None
        if row is None:
            raise Problem(status.HTTP_404_NOT_FOUND, f"Period {period} is not open")
        await audit.record(
            db,
            actor_id=user.id,
            action=action,
            entity="period",
            entity_id=row.id,
            before=before,
            after=audit.snapshot(row),
            origin=origin,
        )
        return PeriodOut.of(row)


@router.post("/{period}/lock", responses={404: {}, 409: {"description": "No published run"}})
async def lock_period(
    period: PeriodPath,
    sm: Sm,
    user: Annotated[User, Depends(require("periods:lock"))],
    origin: From,
    now: Annotated[datetime, Depends(get_now)],
) -> PeriodOut:
    """Lock a month with a published run: it then refuses uploads, confirm, supersede,
    new runs and publishing until an Administrator unlocks it."""
    return await _change(
        sm,
        period,
        lambda db, day: periods.lock(db, day, user.id, now),
        user=user,
        action="period.lock",
        origin=origin,
    )


@router.post("/{period}/unlock", responses={404: {}, 409: {"description": "Not locked"}})
async def unlock_period(
    period: PeriodPath,
    sm: Sm,
    user: Annotated[User, Depends(require("periods:unlock"))],
    origin: From,
) -> PeriodOut:
    return await _change(
        sm, period, periods.unlock, user=user, action="period.unlock", origin=origin
    )
