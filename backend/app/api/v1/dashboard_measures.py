"""The approved measures a dashboard may show (ADR 0012), with what each allows. The web app offers
exactly this, and has the names, definitions and reasons in both languages."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import get_builder_enabled, get_summary_enabled
from app.auth.deps import require
from app.dashboards.measures import MEASURES, SPLITS, Chart, Measure

router = APIRouter(prefix="/dashboard-measures", tags=["dashboards"])


class MeasureOut(BaseModel):
    key: str
    unit: str
    fixed_outcome: str | None
    breakdowns: tuple[str, ...]  # keys of dimensions, the columns of the files among them
    filters: tuple[str, ...]
    charts: tuple[Chart, ...]
    by_month: bool  # can be shown for several months
    better: str | None
    as_of: str
    status: str
    replaced_by: str | None

    @classmethod
    def of(cls, m: Measure) -> "MeasureOut":
        out = cls.model_validate(m, from_attributes=True)
        return out.model_copy(update={"breakdowns": m.splits, "filters": m.takes})


class DimensionOut(BaseModel):
    key: str  # with a dot: a column of a file, such as "ax.network_provider"
    several: bool
    can_be_blank: bool
    values: tuple[str, ...] | None  # null: ask POST /runs/{id}/filter-values


class MeasuresOut(BaseModel):
    enabled: bool  # false: the server does not take widgets made from measures yet
    ai: bool  # true: POST /dashboard-proposals asks the AI for widgets
    measures: list[MeasureOut]
    dimensions: list[DimensionOut]


@router.get("", dependencies=[Depends(require("dashboards:read"))])
async def list_measures(
    enabled: Annotated[bool, Depends(get_builder_enabled)],
    ai: Annotated[bool, Depends(get_summary_enabled)],
) -> MeasuresOut:
    return MeasuresOut(
        enabled=enabled,
        ai=enabled and ai,
        measures=[MeasureOut.of(m) for m in MEASURES.values()],
        dimensions=[DimensionOut.model_validate(d, from_attributes=True) for d in SPLITS.values()],
    )
