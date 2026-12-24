"""POST /runs/{id}/filter-values: the values a filter can take in a run, with how many devices have
each. A POST, so that a customer's name someone types stays out of the web server's address log."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.measures import DIMENSIONS
from app.db import measures
from app.db.exports import fold
from app.db.kpi_lists import Scope
from app.db.results import DeviceFilter, count_devices

router = APIRouter(prefix="/runs", tags=["results"])
SHOWN = 50


class FilterValuesIn(BaseModel):
    dimension: Literal["customer", "company", "product", "service"]
    search: str = Field("", max_length=200)


class FilterValue(BaseModel):
    key: str  # what the filter takes
    label: str
    devices: int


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
    async with sm() as db:
        await readable_run(db, run_id, user)
        found = await measures.values(db, Scope(run_id, ()), DeviceFilter(), body.dimension)
        blank = 0
        if DIMENSIONS[body.dimension].can_be_blank:
            blank = await count_devices(db, run_id, DeviceFilter(blank=(body.dimension,)))
    want = fold(body.search.strip())
    kept = [r for r in found if want in fold(r[1]) or want in fold(r[0])]
    kept.sort(key=lambda r: (-r[2], r[1], r[0]))
    return FilterValuesOut(
        values=[FilterValue(key=k, label=label, devices=n) for k, label, n in kept[:SHOWN]],
        more=len(kept) > SHOWN,
        blank=blank,
    )
