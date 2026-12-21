from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import periods
from app.db.models import Period

router = APIRouter(prefix="/periods", tags=["periods"])

PERIOD_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]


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
    dependencies=[Depends(require("periods:create"))],
    responses={409: {"description": "The period is already open"}},
)
async def open_period(body: PeriodIn, sm: Sm) -> PeriodOut:
    async with sm.begin() as db:
        row = await periods.open_period(db, first_day(body.period))
        if row is None:
            raise Problem(status.HTTP_409_CONFLICT, f"Period {body.period} is already open")
        return PeriodOut.of(row)


PeriodPath = Annotated[str, Path(pattern=PERIOD_PATTERN, examples=["2026-11"])]


async def _change(sm: async_sessionmaker[AsyncSession], period: str, change: Any) -> PeriodOut:
    async with sm.begin() as db:
        try:
            row = await change(db, first_day(period))
        except periods.PeriodChangeRefused as exc:
            raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None
        if row is None:
            raise Problem(status.HTTP_404_NOT_FOUND, f"Period {period} is not open")
        return PeriodOut.of(row)


@router.post("/{period}/lock", responses={404: {}, 409: {"description": "No published run"}})
async def lock_period(
    period: PeriodPath,
    sm: Sm,
    user: Annotated[User, Depends(require("periods:lock"))],
    now: Annotated[datetime, Depends(get_now)],
) -> PeriodOut:
    """Lock a month with a published run: it then refuses uploads, confirm, supersede,
    new runs and publishing until an Administrator unlocks it."""
    return await _change(sm, period, lambda db, day: periods.lock(db, day, user.id, now))


@router.post(
    "/{period}/unlock",
    dependencies=[Depends(require("periods:unlock"))],
    responses={404: {}, 409: {"description": "Not locked"}},
)
async def unlock_period(period: PeriodPath, sm: Sm) -> PeriodOut:
    return await _change(sm, period, periods.unlock)
