"""Reading a run's results (recon.device_result and friends) for the result endpoints."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy import ColumnElement, Text, and_, cast, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.dashboards.fields import FIELDS
from app.db import fields
from app.db.models import (
    ActiveUnitFinding,
    BillingOverdueLine,
    CustomerResult,
    DeviceResult,
    ReconRun,
    RuleCategory,
)
from app.recon.kpis import GAP_FLAGS

NOT_IN_LISTING = "not_in_listing"
# In the month's figures at all, and the 3DT invoice's side of them (ADR 0015).
IN_FIGURES = DeviceResult.outcome != "inactive_not_billed"
COUNTED = and_(DeviceResult.on_invoice.is_(True), IN_FIGURES)
WITH_GAP = "with_gap"  # any of GAP_FLAGS, as the "customers with a gap" KPI counts them


@dataclass(frozen=True)
class DeviceFilter:
    outcome: str | None = None
    company: str | None = None
    customer: str | None = None
    product: str | None = None
    unit_status: str | None = None  # NOT_IN_LISTING: no unit listing row
    region: str | None = None
    probable_swap: bool | None = None
    service: str | None = None  # one of the device's 3DT services
    business_line: str | None = None  # one of the device's AX sheets (41, 49)
    unexplained_group: str | None = None
    category: str | None = None  # the key of one that users made
    distributor: str | None = None  # the id of one, as text
    # What the device has no value for: a dimensions.BlankDimension, or a column of a file.
    blank: Sequence[str] = ()
    fields: Mapping[str, str] = field(default_factory=dict)  # by a key of app.dashboards.fields

    @classmethod
    def of(cls, filters: Mapping[str, Any], blank: Collection[str] = ()) -> "DeviceFilter":
        """From a widget's filters, where a column of a file stands next to the dimensions."""
        own = {k: v for k, v in filters.items() if k not in FIELDS}
        return cls(**own, blank=tuple(blank), fields={k: filters[k] for k in filters.keys() - own})

    def contradicts(self) -> bool:
        """Whether a dimension is asked to be blank and to have a value."""
        return any(
            name in self.fields if name in FIELDS else getattr(self, name) is not None
            for name in self.blank
        )

    async def clauses(self, db: AsyncSession, run_id: int) -> list[ColumnElement[bool]]:
        """For the devices of this run; a column of a file is read from the run's own files."""
        d = DeviceResult
        out: list[ColumnElement[bool]] = []
        if self.outcome is not None:
            out.append(d.outcome == self.outcome)
        if self.company is not None:
            out.append(d.td_company == self.company)
        if self.customer is not None:
            out.append(d.customer_key == self.customer)
        if self.product is not None:
            out.append(d.product_info == self.product)
        if self.unit_status == NOT_IN_LISTING:
            out.append(d.unit_status.is_(None))
        elif self.unit_status is not None:
            out.append(d.unit_status == self.unit_status)
        if self.region is not None:
            out.append(d.td_region == self.region)
        if self.probable_swap is not None:
            out.append(d.probable_swap.is_(self.probable_swap))
        if self.service is not None:
            out.append(d.td_services.any_() == self.service)
        if self.business_line is not None:
            out.append(d.ax_entities.any_() == self.business_line)
        if self.unexplained_group is not None:
            out.append(d.unexplained_group == self.unexplained_group)
        if self.category is not None:
            key = select(RuleCategory.id).where(RuleCategory.key == self.category)
            out.append(d.category_id == key.scalar_subquery())
        if self.distributor is not None:
            out.append(cast(d.distributor_id, Text) == self.distributor)
        none: dict[str, ColumnElement[bool]] = {
            "company": d.td_company.is_(None),
            "product": d.product_info.is_(None),
            "service": func.cardinality(d.td_services) == 0,
            "region": d.td_region.is_(None),
            "business_line": func.cardinality(d.ax_entities) == 0,
            "category": d.category_id.is_(None),
            "distributor": d.distributor_id.is_(None),
        }
        out += [none[name] for name in self.blank if name in none]
        columns = [name for name in self.blank if name not in none]
        if self.fields or columns:
            await fields.ready(db)
            run = await db.get_one(ReconRun, run_id)
            out += [fields.is_value(run, k, v) for k, v in sorted(self.fields.items())]
            out += [fields.is_blank(run, k) for k in columns]
        return out


async def _page[T](
    db: AsyncSession,
    model: type[T],
    run_id: int,
    where: Sequence[ColumnElement[bool]],
    after_id: int | None,
    limit: int | None,
) -> list[T]:
    """Rows of one run in id order; after_id is the cursor, limit None means every row."""
    m: Any = model
    query = select(model).where(m.run_id == run_id, *where).order_by(m.id).limit(limit)
    if after_id is not None:
        query = query.where(m.id > after_id)
    return list(await db.scalars(query))


async def devices(
    db: AsyncSession,
    run_id: int,
    f: DeviceFilter,
    *,
    after_id: int | None,
    limit: int | None,
    extra: Sequence[ColumnElement[bool]] = (),
) -> list[DeviceResult]:
    return await _page(
        db, DeviceResult, run_id, [*await f.clauses(db, run_id), *extra], after_id, limit
    )


async def count_devices(
    db: AsyncSession, run_id: int, f: DeviceFilter, *extra: ColumnElement[bool]
) -> int:
    """How many rows devices() returns for f, all pages together; extra narrows further."""
    d = DeviceResult
    where = (d.run_id == run_id, *await f.clauses(db, run_id), *extra)
    n = await db.scalar(select(func.count()).where(*where))
    return int(n or 0)


async def customers(
    db: AsyncSession, run_id: int, flag: str | None, *, after_id: int | None, limit: int | None
) -> list[CustomerResult]:
    where: list[ColumnElement[bool]] = []
    if flag == WITH_GAP:
        where.append(CustomerResult.flag.in_(GAP_FLAGS))
    elif flag is not None:
        where.append(CustomerResult.flag == flag)
    return await _page(db, CustomerResult, run_id, where, after_id, limit)


class _Named(Protocol):
    run_id: int
    customer_key: str
    customer_from_ax: bool


async def customer_names(db: AsyncSession, rows: Sequence[_Named]) -> list[str]:
    """Each customer or device row's customer name, from the file that names it: an AX
    customer's `Πελάτης Τιμολόγησης` (from any of its devices' AX lines in the row's run; the
    last name in sort order if lines disagree), else its key, which is already the 3DT company.
    Falls back to the key. One query, whatever the number of rows."""
    wanted = {(r.run_id, r.customer_key) for r in rows if r.customer_from_ax}
    names: dict[tuple[int, str], str] = {}
    if wanted:
        d = DeviceResult
        query = (
            select(d.run_id, d.customer_key, func.max(d.ax_billing_customer_name))
            .where(tuple_(d.run_id, d.customer_key).in_(wanted), d.customer_from_ax)
            .where(d.ax_billing_customer_name.is_not(None))
            .group_by(d.run_id, d.customer_key)
        )
        found = (await db.execute(query)).tuples()
        names = {(r, k): n.strip() for r, k, n in found if n and n.strip()}
    return [
        names.get((r.run_id, r.customer_key), r.customer_key)
        if r.customer_from_ax
        else r.customer_key
        for r in rows
    ]


async def customer_distributors(
    db: AsyncSession, run_id: int, rows: Sequence[CustomerResult]
) -> list[list[int]]:
    """The distributors of each customer row's devices, but for the devices in no figure."""
    d = DeviceResult
    found = await db.execute(
        select(d.customer_key, d.customer_from_ax, d.distributor_id)
        .where(d.run_id == run_id, IN_FIGURES)
        .distinct()
        .order_by(d.distributor_id)
    )
    of: dict[tuple[str, bool], list[int]] = {}
    for key, from_ax, distributor_id in found:
        if distributor_id is not None:
            of.setdefault((key, from_ax), []).append(distributor_id)
    return [of.get((r.customer_key, r.customer_from_ax), []) for r in rows]


async def active_findings(
    db: AsyncSession, run_id: int, finding: str | None, *, after_id: int | None, limit: int | None
) -> list[ActiveUnitFinding]:
    where = [] if finding is None else [ActiveUnitFinding.finding == finding]
    return await _page(db, ActiveUnitFinding, run_id, where, after_id, limit)


async def overdue(
    db: AsyncSession, run_id: int, kind: str | None, *, after_id: int | None, limit: int | None
) -> list[BillingOverdueLine]:
    where = [] if kind is None else [BillingOverdueLine.kind == kind]
    return await _page(db, BillingOverdueLine, run_id, where, after_id, limit)


@dataclass(frozen=True)
class Group:
    key: str | None
    devices: int
    outcomes: dict[str, int]


def _groups(rows: Sequence[Any]) -> list[Group]:
    """(key, outcome, count) rows -> one Group per key, most devices first."""
    by_key: dict[str | None, dict[str, int]] = {}
    for key, outcome, n in rows:
        by_key.setdefault(key, {})[outcome] = n
    groups = [Group(k, sum(o.values()), dict(sorted(o.items()))) for k, o in by_key.items()]
    return sorted(groups, key=lambda g: (-g.devices, g.key or ""))


async def by_product(db: AsyncSession, run_id: int) -> list[Group]:
    """The run's devices by unit listing Product Info, without those in no figure."""
    d = DeviceResult
    rows = await db.execute(
        select(d.product_info, d.outcome, func.count())
        .where(d.run_id == run_id, IN_FIGURES)
        .group_by(d.product_info, d.outcome)
    )
    return _groups(rows.all())


async def by_service(db: AsyncSession, run_id: int) -> list[Group]:
    """Counted 3DT devices by service name; a device with two services counts under both."""
    d = DeviceResult
    service = func.unnest(d.td_services).label("service")
    inner = select(service, d.outcome).where(d.run_id == run_id, IN_FIGURES).subquery()
    rows = await db.execute(
        select(inner.c.service, inner.c.outcome, func.count()).group_by(
            inner.c.service, inner.c.outcome
        )
    )
    return _groups(rows.all())


async def unexplained_matrix(
    db: AsyncSession, run_id: int, f: DeviceFilter | None = None
) -> list[tuple[str | None, str, int]]:
    """Unexplained devices by (company in AX or not, unit status); f narrows them as the grid."""
    d = DeviceResult
    status = func.coalesce(d.unit_status, NOT_IN_LISTING)
    where = [] if f is None else await f.clauses(db, run_id)
    rows = await db.execute(
        select(d.unexplained_group, status, func.count())
        .where(d.run_id == run_id, d.outcome == "unexplained", *where)
        .group_by(d.unexplained_group, status)
        .order_by(d.unexplained_group, status)
    )
    return [(g, s, n) for g, s, n in rows]
