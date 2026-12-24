"""Removing a file and deleting a month (ADR 0009). GET .../removal says what would go, and
refuses with the same reasons as DELETE, so the question on the screen can be answered."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_origin, get_sm, get_upload_dir
from app.api.problems import Problem
from app.api.v1.periods import PeriodPath, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, batches, periods, removal
from app.db.models import ImportBatch, Period

router = APIRouter(tags=["removal"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Uploads = Annotated[Path, Depends(get_upload_dir)]
Origin = Annotated[audit.Origin, Depends(get_origin)]
FileRemover = Annotated[User, Depends(require("imports:delete"))]
MonthRemover = Annotated[User, Depends(require("periods:delete"))]
REFUSED = {"description": "A month it touches is locked, or an import, run or export is at work"}


class RemovalOut(BaseModel):
    files: int
    runs: int = Field(description="Runs that used the file, or all of the month's")
    exports: int
    cases: int = Field(description="Review cases that stay, waiting for the month's new data")
    unpublished: list[str] = Field(description="Months left with no published results")
    trends: list[str] = Field(description="Months whose figures leave the trend chart")

    @classmethod
    def of(cls, i: removal.Impact) -> "RemovalOut":
        return cls(
            files=i.files,
            runs=i.runs,
            exports=i.exports,
            cases=i.cases,
            unpublished=[f"{m:%Y-%m}" for m in i.unpublished],
            trends=[f"{m:%Y-%m}" for m in i.trends],
        )


async def _batch(db: AsyncSession, batch_id: int) -> ImportBatch:
    batch = await batches.get_batch(db, batch_id)
    if batch is None:
        raise Problem(status.HTTP_404_NOT_FOUND, "Import not found")
    return batch


async def _month(db: AsyncSession, period: str) -> Period:
    month = await periods.get_period(db, first_day(period))
    if month is None:
        raise Problem(status.HTTP_404_NOT_FOUND, f"Period {period} is not open")
    return month


def _refused(exc: removal.RemovalRefused) -> Problem:
    return Problem(status.HTTP_409_CONFLICT, str(exc))


@router.get("/imports/{batch_id}/removal", responses={404: {}, 409: REFUSED})
async def import_removal(batch_id: int, sm: Sm, _: FileRemover) -> RemovalOut:
    async with sm() as db:
        try:
            return RemovalOut.of(await removal.batch_impact(db, await _batch(db, batch_id)))
        except removal.RemovalRefused as exc:
            raise _refused(exc) from None


@router.delete("/imports/{batch_id}", responses={404: {}, 409: REFUSED})
async def remove_import(
    batch_id: int, sm: Sm, user: FileRemover, upload_dir: Uploads, origin: Origin
) -> RemovalOut:
    """Remove a file, its rows, and every run that used it. This can't be undone."""
    async with sm.begin() as db:
        try:
            batch = await _batch(db, batch_id)
            impact, files = await removal.remove_batch(db, batch, user.id, origin)
        except removal.RemovalRefused as exc:
            raise _refused(exc) from None
    await removal.delete_stored(sm, upload_dir, files)
    return RemovalOut.of(impact)


@router.get("/periods/{period}/removal", responses={404: {}, 409: REFUSED})
async def period_removal(period: PeriodPath, sm: Sm, _: MonthRemover) -> RemovalOut:
    async with sm() as db:
        try:
            month = await _month(db, period)
            return RemovalOut.of(await removal.period_impact(db, month.period))
        except removal.RemovalRefused as exc:
            raise _refused(exc) from None


@router.delete("/periods/{period}", responses={404: {}, 409: REFUSED})
async def delete_period(
    period: PeriodPath, sm: Sm, user: MonthRemover, upload_dir: Uploads, origin: Origin
) -> RemovalOut:
    """Delete a month with its files, runs, exports and trend figures. This can't be undone."""
    async with sm.begin() as db:
        try:
            month = await _month(db, period)
            impact, files = await removal.remove_period(db, month, user.id, origin)
        except removal.RemovalRefused as exc:
            raise _refused(exc) from None
    await removal.delete_stored(sm, upload_dir, files)
    return RemovalOut.of(impact)
