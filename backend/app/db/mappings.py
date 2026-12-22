"""Customer mapping queue (plan 6.4, phase-7 spec).

The queue is read from the latest published run: 3DT companies whose devices got no AX
customer. A confirmed mapping (company -> AX billing code) is used by every later run in the
customer roll-up (engine step 8); it never changes a published run.
"""

from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AppUser, Customer, CustomerAlias, DeviceResult, ReconRun
from app.imports.keys import vehicle_key
from app.recon.engine import company_key, unit_name_keys

SOURCE = "invoice_3dt"
SUGGESTIONS_MAX = 5
SIMILAR_ENOUGH = 0.6  # a name-only suggestion needs at least this difflib ratio


@dataclass(frozen=True)
class Suggestion:
    ax_billing_code: str
    name: str | None
    shared_vehicles: int
    similarity: float


@dataclass(frozen=True)
class Queued:
    company: str
    devices: int
    suggestions: list[Suggestion]


@dataclass(frozen=True)
class Confirmed:
    id: int
    company: str
    ax_billing_code: str | None
    customer_name: str
    confirmed_by: int | None
    confirmed_by_name: str | None


class UnknownCode(Exception):
    """The latest published run has no AX customer with that code (422)."""


async def customer_map(db: AsyncSession) -> dict[str, str]:
    """Confirmed company key -> AX billing code, for the engine."""
    rows = await db.execute(
        select(CustomerAlias.normalised_key, Customer.ax_billing_code)
        .join(Customer, Customer.id == CustomerAlias.customer_id)
        .where(CustomerAlias.source == SOURCE, Customer.ax_billing_code.is_not(None))
    )
    return {k: code for k, code in rows.tuples() if code is not None}


async def latest_published_run(db: AsyncSession) -> int | None:
    return await db.scalar(
        select(ReconRun.id)
        .where(ReconRun.status == "published")
        .order_by(ReconRun.period.desc())
        .limit(1)
    )


async def _ax_customers(db: AsyncSession, run_id: int) -> dict[str, str | None]:
    rows = await db.execute(
        select(DeviceResult.ax_billing_customer_code, DeviceResult.ax_billing_customer_name)
        .where(DeviceResult.run_id == run_id, DeviceResult.ax_billing_customer_code.is_not(None))
        .distinct()
    )
    names: dict[str, str | None] = {}
    for code, name in rows.tuples():
        if code is not None:
            names.setdefault(code, name)
    return names


async def queue(db: AsyncSession, run_id: int, *, offset: int, limit: int) -> list[Queued]:
    """Companies without an AX customer and without a confirmed mapping, most devices first;
    suggestions ranked by shared vehicles, then name similarity."""
    rows = (
        await db.execute(
            select(DeviceResult.td_company, DeviceResult.td_unit_name).where(
                DeviceResult.run_id == run_id,
                DeviceResult.customer_from_ax.is_(False),
                DeviceResult.td_company.is_not(None),
            )
        )
    ).tuples()
    mapped = set(await customer_map(db))
    devices: dict[str, int] = defaultdict(int)
    shown: dict[str, str] = {}
    unit_keys: dict[str, set[str]] = defaultdict(set)
    for company, unit_name in rows:
        key = company_key(company or "")
        if not key or key in mapped:
            continue
        shown.setdefault(key, company or "")
        devices[key] += 1
        unit_keys[key] |= unit_name_keys(unit_name)
    ordered = sorted(devices, key=lambda k: (-devices[k], shown[k]))[offset : offset + limit]
    if not ordered:
        return []
    names = await _ax_customers(db, run_id)
    by_vehicle: dict[str, set[str]] = defaultdict(set)
    ax_rows = await db.execute(
        select(DeviceResult.ax_vehicle, DeviceResult.ax_billing_customer_code).where(
            DeviceResult.run_id == run_id,
            DeviceResult.ax_vehicle.is_not(None),
            DeviceResult.ax_billing_customer_code.is_not(None),
        )
    )
    for vehicle, code in ax_rows.tuples():
        vkey = vehicle_key(vehicle or "")
        if vkey and code:
            by_vehicle[vkey].add(code)
    return [
        Queued(shown[k], devices[k], _suggest(k, unit_keys[k], by_vehicle, names)) for k in ordered
    ]


def _suggest(
    key: str,
    unit_keys: set[str],
    by_vehicle: dict[str, set[str]],
    names: dict[str, str | None],
) -> list[Suggestion]:
    shared: dict[str, int] = defaultdict(int)
    for vkey in unit_keys:
        for code in by_vehicle.get(vkey, ()):
            shared[code] += 1
    found = []
    matcher = SequenceMatcher(None, b=key)  # b is the company: its index is built once
    for code, name in names.items():
        matcher.set_seq1(company_key(name or ""))
        similarity = matcher.ratio() if name else 0.0
        if shared[code] or similarity >= SIMILAR_ENOUGH:
            found.append(Suggestion(code, name, shared[code], similarity))
    found.sort(key=lambda s: (-s.shared_vehicles, -s.similarity, s.ax_billing_code))
    return found[:SUGGESTIONS_MAX]


async def confirmed(db: AsyncSession, *, after_id: int | None, limit: int) -> list[Confirmed]:
    query = (
        select(CustomerAlias, Customer, AppUser.display_name)
        .join(Customer, Customer.id == CustomerAlias.customer_id)
        .outerjoin(AppUser, AppUser.id == CustomerAlias.confirmed_by)
        .where(CustomerAlias.source == SOURCE)
        .order_by(CustomerAlias.id)
        .limit(limit)
    )
    if after_id is not None:
        query = query.where(CustomerAlias.id > after_id)
    return [
        Confirmed(a.id, a.raw_name, c.ax_billing_code, c.name, a.confirmed_by, who)
        for a, c, who in (await db.execute(query)).tuples()
    ]


async def apply(
    db: AsyncSession, items: list[tuple[str, str | None]], user_id: int
) -> tuple[int, int]:
    """Confirm (company, code) or clear (company, None). Returns (confirmed, cleared)."""
    run_id = await latest_published_run(db)
    names = await _ax_customers(db, run_id) if run_id is not None else {}
    confirmed_n = cleared_n = 0
    for company, code in items:
        key = company_key(company)
        if code is None:
            gone = await db.scalars(
                delete(CustomerAlias)
                .where(CustomerAlias.source == SOURCE, CustomerAlias.normalised_key == key)
                .returning(CustomerAlias.id)
            )
            cleared_n += len(gone.all())
            continue
        if code not in names:
            raise UnknownCode("The latest published run has no AX customer with that code")
        await db.execute(
            insert(Customer)
            .values(ax_billing_code=code, name=names[code] or code)
            .on_conflict_do_nothing(index_elements=["ax_billing_code"])
        )
        customer_id = await db.scalar(select(Customer.id).where(Customer.ax_billing_code == code))
        values = {
            "raw_name": company.strip(),
            "customer_id": customer_id,
            "match_type": "manual",
            "confirmed_by": user_id,
        }
        await db.execute(
            insert(CustomerAlias)
            .values(source=SOURCE, normalised_key=key, **values)
            .on_conflict_do_update(index_elements=["source", "normalised_key"], set_=values)
        )
        confirmed_n += 1
    return confirmed_n, cleared_n
