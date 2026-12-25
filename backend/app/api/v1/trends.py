"""GET /trends (plan 6.3): one point per month that has a period_kpi row."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.auth.deps import require
from app.db import trends
from app.db.models import PeriodKpi
from app.db.runs import KPI_FIELDS

router = APIRouter(prefix="/trends", tags=["results"])

Month = Annotated[str | None, Query(pattern=PERIOD_PATTERN, examples=["2026-11"])]


class TrendPoint(BaseModel):
    period: str
    run_id: int | None
    # Loaded from dash_history.csv, not from a run: months before November 2026 came from
    # the old one-sheet script and are not comparable with engine runs.
    history_loaded: bool
    td_units: int | None
    ax_units: int | None
    matched: int | None
    td_only: int | None
    ax_only: int | None
    routes: int | None
    templates: int | None
    standby: int | None
    once: int | None
    name_matched: int | None
    ended_line_still_invoiced: int | None
    own_category: int | None  # None for a month published before categories
    probable_swaps: int | None
    td_only_name_match: int | None
    ax_only_name_match: int | None
    td_only_silent_90d: int | None
    ax_vehicles_without_serial: int | None
    customers_ok: int | None
    customers_gap: int | None
    customers_routes: int | None
    match_pct: float | None

    @classmethod
    def of(cls, row: PeriodKpi) -> "TrendPoint":
        return cls(
            period=row.period.strftime("%Y-%m"),
            run_id=row.run_id,
            history_loaded=row.run_id is None,
            **{f: getattr(row, f) for f in KPI_FIELDS},
        )


@router.get("", dependencies=[Depends(require("runs:read"))], responses={422: {}})
async def get_trends(
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
    from_: Annotated[str | None, Query(alias="from", pattern=PERIOD_PATTERN)] = None,
    to: Month = None,
) -> list[TrendPoint]:
    """Months in order; a month with no row is absent, not zero."""
    if from_ is not None and to is not None and from_ > to:
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "from is after to")
    async with sm() as db:
        rows = await trends.series(
            db, first_day(from_) if from_ else None, first_day(to) if to else None
        )
    return [TrendPoint.of(r) for r in rows]
