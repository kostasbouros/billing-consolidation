"""POST /runs/{id}/widget-data (plan 6.6, phase-6 spec): data for many widgets in one call.

Computed with the viewer's permissions: the run is read through readable_run, so a Viewer or
Auditor gets 404 for an unpublished run whoever shared the dashboard. A widget type or version
the catalogue no longer has answers 'retired'; a config that does not validate answers
'invalid'; one whose query fails or takes too long answers 'error'. None stops the other widgets.
"""

import logging
import time
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_builder_enabled, get_now, get_sm
from app.api.problems import Problem
from app.api.v1.results import DeviceOut
from app.api.v1.runs import readable_run
from app.api.v1.trends import TrendPoint
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.catalogue import (
    MEASURE,
    RefusedWidget,
    UnknownWidget,
    validate_widget,
)
from app.dashboards.measures import MEASURES, Refusal
from app.db import connections, kpi_lists, measures, results, trends, widgets
from app.db.models import ReconRun

router = APIRouter(prefix="/runs", tags=["dashboards"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("runs:read"))]
WidgetError = Literal["timeout", "query_failed", "time_budget"]

log = logging.getLogger("app.widgets")
# No widget is started after this many seconds of one request: 50 widgets at the 5 s query limit
# would otherwise outlast the web server's 120 s (frontend/nginx.conf).
BUDGET_S = 20.0
_clock = time.monotonic


class WidgetIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: str
    version: int
    config: dict[str, Any] = {}
    language: measures.Language | None = None  # orders the names of categories; None: English


class WidgetDataIn(BaseModel):
    widgets: list[WidgetIn] = Field(max_length=50)


class WidgetResult(BaseModel):
    id: str
    status: Literal["ok", "retired", "invalid", "error"]
    data: dict[str, Any] | None
    error: WidgetError | None = None  # only sent with status 'error'
    reason: Refusal | None = None  # only sent with 'invalid', for a widget made from a measure


class WidgetDataOut(BaseModel):
    results: list[WidgetResult]


@router.post(
    "/{run_id}/widget-data",
    responses={404: {}, 409: {}, 422: {}},
    response_model_exclude_unset=True,
)
async def widget_data(
    run_id: int,
    body: WidgetDataIn,
    sm: Sm,
    user: Reader,
    now: Annotated[datetime, Depends(get_now)],
    builder: Annotated[bool, Depends(get_builder_enabled)],
) -> WidgetDataOut:
    out = []
    started = _clock()
    async with sm() as db:
        run = await readable_run(db, run_id, user)
    if run.totals is None:  # as GET /runs/{id}/kpis: no results is not a row of zeros
        raise Problem(status.HTTP_409_CONFLICT, f"The run has no results; it is {run.status}")
    for w in body.widgets:
        try:
            if w.type == MEASURE and not builder:
                raise UnknownWidget(w.type)
            config = validate_widget(w.type, w.version, w.config)
        except UnknownWidget:
            out.append(WidgetResult(id=w.id, status="retired", data=None))
            continue
        except RefusedWidget as exc:
            out.append(WidgetResult(id=w.id, status="invalid", data=None, reason=exc.reason))
            continue
        except ValidationError:
            out.append(WidgetResult(id=w.id, status="invalid", data=None))
            continue
        begun = _clock()
        if begun - started >= BUDGET_S:
            out.append(_failed(w, "time_budget", 0))
            continue
        try:
            # A session of its own: a query past its time limit costs the whole connection, not
            # only its savepoint, so the next widget must not share it.
            async with sm() as db:
                data = await _data(
                    db, run, w.type, config.model_dump(), now.date(), w.language or "en"
                )
        except Exception as exc:  # whatever went wrong, the other widgets still answer
            code: WidgetError = "timeout" if isinstance(exc, TimeoutError) else "query_failed"
            out.append(_failed(w, code, _clock() - begun, type(exc).__name__))
            continue
        answer: Literal["ok", "invalid"] = "invalid" if data is None else "ok"
        out.append(WidgetResult(id=w.id, status=answer, data=data))
    return WidgetDataOut(results=out)


def _failed(w: WidgetIn, code: WidgetError, seconds: float, why: str = "-") -> WidgetResult:
    """Logged without the settings or the error's own text: both can name a customer."""
    log.warning("widget %s: %s after %.1f s (%s)", w.type, code, seconds, why)
    return WidgetResult(id=w.id, status="error", data=None, error=code)


async def _data(
    db: AsyncSession,
    run: ReconRun,
    type_: str,
    config: dict[str, Any],
    today: date,
    language: measures.Language,
) -> dict[str, Any] | None:
    f = results.DeviceFilter.of(config.get("filters", {}), config.get("blank", ()))
    if type_ == MEASURE:
        split = config["break_down_by"]
        measure = MEASURES[config["measure"]]
        sort, limit = config["sort"], config["limit"]
        over = (config["months"], config["years"], config["change"])
        if any(over):
            months, years, change = over
            by_month = await measures.over_months(
                db, run, measure, f, split, sort, limit, months, today, years, change, language
            )
            return {**by_month, "chart": config["chart"] or ("table" if split else "bar")}
        got = await measures.data(db, run, measure, f, split, sort, limit, today, language)
        return {**got, "chart": config["chart"] or ("bar" if split else "number")}
    if type_ == "kpi_card":
        name = config["kpi"]
        if name in kpi_lists.WITHOUT_FILTERS and f != results.DeviceFilter():
            return None  # it has no device dimensions to filter on
        if name in kpi_lists.TEAM_KPIS:
            return await kpi_lists.team_kpi(db, run, name, f, today)
        now = await widgets.kpi(db, run.id, name, f)
        before = await kpi_lists.previous_published(db, run)
        then = None if before is None else await widgets.kpi(db, before.id, name, f)
        data: dict[str, Any] = {"value": now.value, "previous": then and then.value}
        if name == "matched":
            data["percent"] = now.percent
            data["previous_percent"] = then and then.percent
        if name in kpi_lists.BETTER:
            data["better"] = kpi_lists.BETTER[name]
        return data
    if type_ == "outcome_bar":
        return {"segments": await widgets.outcome_segments(db, run.id, f)}
    if type_ == "trend_12m":
        points = (await trends.series(db, None, run.period))[-12:]
        return {"points": [TrendPoint.of(p).model_dump(mode="json") for p in points]}
    if type_ == "top_customers_by_gap":
        gaps = await widgets.customer_gaps(db, run.id, f, config["n"])
        return {"customers": [_as_dict(g) for g in gaps]}
    if type_ == "unexplained_matrix":
        rows = await results.unexplained_matrix(db, run.id, f)
        return {
            "rows": [{"unexplained_group": g, "unit_status": s, "devices": n} for g, s, n in rows]
        }
    if type_ == "import_status":
        strip = await widgets.import_status(db, run)
        return {
            "sources": [_as_dict(s) for s in strip.sources],
            "finished_at": strip.finished_at and strip.finished_at.isoformat(),
            "published_at": strip.published_at and strip.published_at.isoformat(),
        }
    if type_ == "connections_by_product":
        products, total = await connections.by_product(db, run)
        return {"products": [_as_dict(p) for p in products], "total": _as_dict(total)}
    if type_ in ("connections_b2b", "connections_b2c"):
        months, year = await connections.by_month(db, run, b2c=type_ == "connections_b2c")
        return {
            "months": [_as_dict(m) | {"period": m.period.strftime("%Y-%m")} for m in months],
            "year": _as_dict(year),
        }
    if type_ == "device_list":
        found = await results.devices(db, run.id, f, after_id=None, limit=config["limit"])
        names = await results.customer_names(db, found)
        devices = [DeviceOut.of(d, n) for d, n in zip(found, names, strict=True)]
        return {"devices": [d.model_dump(mode="json") for d in devices]}
    return None


def _as_dict(row: Any) -> dict[str, Any]:
    return {k: getattr(row, k) for k in row.__slots__}
