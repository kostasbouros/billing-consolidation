"""A run's results (plan 6.3): KPIs, devices, customers and the breakdowns. No euro fields
(ADR 0001). Each endpoint reads the run through readable_run, so a Viewer or Auditor gets 404
for an unpublished run."""

from datetime import date, datetime
from typing import Annotated, Any, Literal, get_args

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_sm
from app.api.problems import Problem
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.fields import FIELDS, can_be_blank
from app.db import kpi_lists, marks, results
from app.db.models import ActiveUnitFinding, BillingOverdueLine, CustomerResult, DeviceResult
from app.dimensions import (
    DeviceListName,
    OutcomeName,
    Region,
    UnexplainedGroup,
    UnitStatus,
)

router = APIRouter(prefix="/runs", tags=["results"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("runs:read"))]
CustomerFlag = Literal[
    "ok",
    "routes",
    "template",
    "standby",
    "once",
    "matched_vehicle",
    "own_category",
    "3dt_bills_more",
    "ax_bills_more",
    "same_count_different_units",
    "with_gap",  # any of the last three
]
FindingName = Literal[
    "g4s_internal",
    "routes",
    "template",
    "standby",
    "once",
    "vehicle_billed_other_serial",
    "vehicle_billed_no_serial",
    "ax_line_not_charged",
    "not_invoiced_anywhere",
    "own_category",
]
BLANK_AND_VALUE = "A filter can't be blank and have a value"
FlagKind = Literal["overdue", "no_last_invoice_date", "unknown_frequency"]


class MarkOut(BaseModel):
    """What a person set by hand: a label that changes no figure."""

    product: str | None
    status: str | None
    note: str | None = Field(description="With cases:read only, as is by")
    by: str | None
    at: datetime


class DeviceOut(BaseModel):
    device_key: str
    outcome: str
    on_invoice: bool
    on_ax: bool
    customer_key: str
    customer_from_ax: bool
    customer_name: str = Field(
        description="As on Customers: the AX customer's billing name, else the 3DT company"
    )
    td_region: str | None
    td_company: str | None
    td_unit_name: str | None
    td_services: list[str]
    td_invoice_no: str | None
    ax_billing_customer_code: str | None
    ax_billing_customer_name: str | None
    ax_vehicle: str | None
    ax_entities: list[str]
    ax_products: list[str]
    review_reason: str | None
    probable_swap: bool
    unexplained_group: str | None
    unit_status: str | None
    last_data_days: int | None
    product_info: str | None
    unit_model: str | None
    sim: str | None
    created_date: datetime | None
    category: str | None = Field(
        default=None, description="Key of a category users made, whatever the outcome"
    )
    distributor_id: int | None = None
    mark: MarkOut | None = None

    @classmethod
    def of(cls, d: DeviceResult, customer_name: str) -> "DeviceOut":
        return cls.model_validate(
            {
                **{f: getattr(d, f) for f in cls.model_fields if hasattr(d, f)},
                "customer_name": customer_name,
            }
        )


def _mark(m: marks.Mark | None, user: User) -> MarkOut | None:
    if m is None:
        return None
    reads = "cases:read" in user.permissions
    return MarkOut(
        product=m.product,
        status=m.status,
        note=m.note if reads else None,
        by=m.by if reads else None,
        at=m.at,
    )


class CustomerOut(BaseModel):
    customer_key: str
    customer_from_ax: bool
    customer_name: str = Field(
        description="AX `Πελάτης Τιμολόγησης` when customer_from_ax, else the 3DT company"
    )
    td_devices: int
    ax_devices: int
    outcomes: dict[str, int]
    gap: int
    flag: str
    distributors: list[int] = Field(description="Ids, of the devices this row counts")

    @classmethod
    def of(cls, c: CustomerResult, name: str, distributors: list[int]) -> "CustomerOut":
        # An inactive device that AX does not bill is in no customer row (ADR 0015).
        names = [o for o in get_args(OutcomeName) if o != "inactive_not_billed"]
        return cls(
            customer_key=c.customer_key,
            customer_from_ax=c.customer_from_ax,
            customer_name=name,
            td_devices=c.td_devices,
            ax_devices=c.ax_devices,
            outcomes={o: getattr(c, o) for o in names if getattr(c, o)},
            gap=c.gap,
            flag=c.flag,
            distributors=distributors,
        )


class FindingOut(BaseModel):
    device_key: str
    finding: str
    company: str | None
    unit_name: str | None
    product_type: str | None
    category: str | None = None
    distributor_id: int | None = None


class OverdueOut(BaseModel):
    ax_line_id: int | None
    ax_entity: str
    agreement: str | None
    line_no: str | None
    kind: str
    due: date | None


class KpisOut(BaseModel):
    period: str
    devices: int
    td_devices: int
    ax_devices: int
    outcomes: dict[str, int]
    td_outcomes: dict[str, int]
    ax_outcomes: dict[str, int]
    kpi: dict[str, float]


class ProductOut(BaseModel):
    product_info: str | None
    devices: int
    outcomes: dict[str, int]


class ServiceOut(BaseModel):
    service: str | None
    devices: int
    outcomes: dict[str, int]


class UnexplainedOut(BaseModel):
    unexplained_group: str | None
    unit_status: str
    devices: int


@router.get("/{run_id}/kpis", responses={404: {}, 409: {"description": "No results yet"}})
async def run_kpis(run_id: int, sm: Sm, user: Reader) -> KpisOut:
    async with sm() as db:
        run = await readable_run(db, run_id, user)
    totals: dict[str, Any] | None = run.totals
    if totals is None:
        raise Problem(status.HTTP_409_CONFLICT, f"The run has no results; it is {run.status}")
    return KpisOut(period=run.period.strftime("%Y-%m"), **totals)


def _columns(given: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for text in given:
        key, _, value = text.partition("=")
        if key not in FIELDS or not value or key in out:
            raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "A field is a column=value, once")
        out[key] = value
    return out


@router.get("/{run_id}/devices", responses={404: {}, 422: {}})
async def run_devices(
    run_id: int,
    sm: Sm,
    user: Reader,
    outcome: OutcomeName | None = None,
    company: Annotated[str | None, Query(description="3DT company, as written")] = None,
    customer: Annotated[str | None, Query(description="customer_key")] = None,
    product: Annotated[str | None, Query(description="Unit listing Product Info")] = None,
    unit_status: UnitStatus | None = None,
    region: Region | None = None,
    probable_swap: bool | None = None,
    service: Annotated[str | None, Query(description="3DT service name, as written")] = None,
    business_line: Annotated[str | None, Query(description="AX sheet, e.g. 41 or 49")] = None,
    unexplained_group: UnexplainedGroup | None = None,
    category: Annotated[str | None, Query(description="Key, as in /rule-categories")] = None,
    distributor: Annotated[str | None, Query(description="Id, as in /distributors")] = None,
    blank: Annotated[
        list[str] | None,
        Query(description="Only devices with no value for this filter or field; may repeat"),
    ] = None,
    field: Annotated[
        list[str] | None,
        Query(description="A column of the files, as ax.network_provider=COSMOTE; may repeat"),
    ] = None,
    kpi_list: Annotated[
        DeviceListName | None,
        Query(
            alias="list",
            description="A KPI card's list; resolved_unexplained: last month's rows",
        ),
    ] = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 200,
) -> pages.Page[DeviceOut]:
    if not all(can_be_blank(b) for b in blank or ()):
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such filter to be blank")
    f = results.DeviceFilter(
        outcome,
        company,
        customer,
        product,
        unit_status,
        region,
        probable_swap,
        service,
        business_line,
        unexplained_group,
        category,
        distributor,
        tuple(blank or ()),
        _columns(field or []),
    )
    if f.contradicts():
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, BLANK_AND_VALUE)
    async with sm() as db:
        run = await readable_run(db, run_id, user)
        after = pages.decode(cursor)
        if kpi_list is None:
            rows = await results.devices(db, run_id, f, after_id=after, limit=limit)
        else:
            rows = await kpi_lists.list_devices(db, run, kpi_list, f, after_id=after, limit=limit)
        marked = await marks.current(db, [d.device_key for d in rows])
        names = await results.customer_names(db, rows)
    items = [
        DeviceOut.of(d, n).model_copy(update={"mark": _mark(marked.get(d.device_key), user)})
        for d, n in zip(rows, names, strict=True)
    ]
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get("/{run_id}/ended-lines", responses={404: {}})
async def run_ended_lines(
    run_id: int, sm: Sm, user: Reader, cursor: pages.Cursor = None, limit: pages.Limit = 200
) -> pages.Page[DeviceOut]:
    """3DT devices still invoiced whose AX lines all ended before the month."""
    return await run_devices(
        run_id, sm, user, outcome="ended_line_still_invoiced", cursor=cursor, limit=limit
    )


@router.get("/{run_id}/customers", responses={404: {}})
async def run_customers(
    run_id: int,
    sm: Sm,
    user: Reader,
    flag: CustomerFlag | None = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 200,
) -> pages.Page[CustomerOut]:
    async with sm() as db:
        await readable_run(db, run_id, user)
        rows = await results.customers(db, run_id, flag, after_id=pages.decode(cursor), limit=limit)
        names = await results.customer_names(db, rows)
        of = await results.customer_distributors(db, run_id, rows)
    items = [CustomerOut.of(c, n, d) for c, n, d in zip(rows, names, of, strict=True)]
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get("/{run_id}/products", responses={404: {}})
async def run_products(run_id: int, sm: Sm, user: Reader) -> list[ProductOut]:
    """Every device of the run by unit listing Product Info (null: not in the listing or
    blank), most devices first."""
    async with sm() as db:
        await readable_run(db, run_id, user)
        groups = await results.by_product(db, run_id)
    return [ProductOut(product_info=g.key, devices=g.devices, outcomes=g.outcomes) for g in groups]


@router.get("/{run_id}/services", responses={404: {}})
async def run_services(run_id: int, sm: Sm, user: Reader) -> list[ServiceOut]:
    """3DT devices by invoice service name; a device on two services counts under both."""
    async with sm() as db:
        await readable_run(db, run_id, user)
        groups = await results.by_service(db, run_id)
    return [ServiceOut(service=g.key, devices=g.devices, outcomes=g.outcomes) for g in groups]


@router.get("/{run_id}/unexplained", responses={404: {}})
async def run_unexplained(run_id: int, sm: Sm, user: Reader) -> list[UnexplainedOut]:
    """Unexplained devices by whether their company is billed in AX, and unit status."""
    async with sm() as db:
        await readable_run(db, run_id, user)
        rows = await results.unexplained_matrix(db, run_id)
    return [UnexplainedOut(unexplained_group=g, unit_status=s, devices=n) for g, s, n in rows]


@router.get("/{run_id}/active-findings", responses={404: {}})
async def run_active_findings(
    run_id: int,
    sm: Sm,
    user: Reader,
    finding: FindingName | None = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 200,
) -> pages.Page[FindingOut]:
    async with sm() as db:
        await readable_run(db, run_id, user)
        rows: list[ActiveUnitFinding] = await results.active_findings(
            db, run_id, finding, after_id=pages.decode(cursor), limit=limit
        )
    items = [FindingOut.model_validate(r, from_attributes=True) for r in rows]
    return pages.page(items, rows[-1].id if rows else None, limit)


@router.get("/{run_id}/overdue", responses={404: {}})
async def run_overdue(
    run_id: int,
    sm: Sm,
    user: Reader,
    kind: FlagKind | None = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 200,
) -> pages.Page[OverdueOut]:
    """Active ΧΡΕΩΣΗ lines whose next invoice was due before the month ended, or that
    cannot be checked (no last invoice date, unknown frequency)."""
    async with sm() as db:
        await readable_run(db, run_id, user)
        rows: list[BillingOverdueLine] = await results.overdue(
            db, run_id, kind, after_id=pages.decode(cursor), limit=limit
        )
    items = [OverdueOut.model_validate(r, from_attributes=True) for r in rows]
    return pages.page(items, rows[-1].id if rows else None, limit)
