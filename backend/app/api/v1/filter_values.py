"""POST /runs/{id}/filter-values: the values a filter can take in a run, with how many devices have
each, or how many connections or subscriptions for a measure of those. A POST, so that a customer's
name someone types stays out of the web server's address log."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.problems import Problem
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.measures import MEASURES, SPLITS
from app.db import measures
from app.db.exports import fold

router = APIRouter(prefix="/runs", tags=["results"])
SHOWN = 50


class FilterValuesIn(BaseModel):
    dimension: str  # one whose values are not fixed: "customer", "ax.network_provider"
    measure: str | None = None  # what the filter is for; none: devices
    search: str = Field("", max_length=200)


class FilterValue(BaseModel):
    key: str  # what the filter takes
    label: str
    devices: int  # or what the measure counts


class FilterValuesOut(BaseModel):
    values: list[FilterValue]  # most devices first
    more: bool
    blank: int  # devices with no value


@router.post("/{run_id}/filter-values", responses={404: {}, 422: {}})
async def filter_values(
    run_id: int,
    body: FilterValuesIn,
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
    user: Annotated[User, Depends(require("runs:read"))],
) -> FilterValuesOut:
    measure = None if body.measure is None else MEASURES.get(body.measure)
    known = SPLITS.get(body.dimension)
    if known is None or known.values is not None or (body.measure and measure is None):
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such filter")
    if measure is not None and body.dimension not in measure.takes:
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "That measure has no such filter")
    async with sm() as db:
        run = await readable_run(db, run_id, user)
        found, blank = await measures.choices(db, run, measure, body.dimension)
    want = fold(body.search.strip())
    kept = [r for r in found if want in fold(r[1]) or want in fold(r[0])]
    kept.sort(key=lambda r: (-r[2], r[1], r[0]))
    return FilterValuesOut(
        values=[FilterValue(key=k, label=label, devices=n) for k, label, n in kept[:SHOWN]],
        more=len(kept) > SHOWN,
        blank=blank,
    )
