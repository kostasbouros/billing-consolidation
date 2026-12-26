"""One reconciliation of a period: plan section 2, steps 1 to 8 and 10 (step 9 is Phase 9).

Pure function of its inputs. Messages and logs never carry IMEIs, plates or names.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.imports.ax import AxFile, AxLine
from app.imports.invoice import InvoiceFile
from app.imports.keys import device_key, latin, vehicle_key
from app.imports.units import Unit, UnitListing
from app.recon.billing import BillingFlag, billing_flags
from app.recon.period import Period, is_active_in
from app.recon.rules import Category, Facts, FieldName, RuleSet

CHARGE = "ΧΡΕΩΣΗ"
# Recorded on each run. Raise it with any change that can alter a result.
ENGINE_VERSION = "5"


class Outcome(StrEnum):
    MATCHED_ID = "matched_id"
    MATCHED_VEHICLE = "matched_vehicle"
    ROUTES = "routes"
    TEMPLATE = "template"
    STANDBY = "standby"
    ONCE = "once"
    ENDED_LINE_STILL_INVOICED = "ended_line_still_invoiced"
    INACTIVE_NOT_BILLED = "inactive_not_billed"  # on the invoice, in no figure (ADR 0015)
    UNEXPLAINED = "unexplained"
    AX_ONLY = "ax_only"
    OWN_CATEGORY = "own_category"  # explained by a category users made (ADR 0016)


@dataclass(frozen=True)
class DeviceResult:
    device_key: str
    outcome: Outcome
    on_invoice: bool = False
    on_ax: bool = False  # has a ΧΡΕΩΣΗ line active in the period
    customer_id: str = ""
    customer_from_ax: bool = False  # False: customer_id is the 3DT company
    td_region: str | None = None  # greece / international
    td_company: str | None = None
    td_unit_name: str | None = None
    td_services: tuple[str, ...] = ()
    td_invoice_no: str | None = None
    ax_billing_customer_code: str | None = None
    ax_billing_customer_name: str | None = None
    ax_vehicle: str | None = None
    ax_entities: tuple[str, ...] = ()
    ax_products: tuple[str, ...] = ()
    review_reason: str | None = None
    probable_swap: bool = False
    unexplained_group: str | None = None  # company_in_ax / company_not_in_ax, unexplained only
    category: str | None = None  # key of the own category it is in, whatever its outcome
    unit_status: str | None = None  # None: not in the unit listing
    last_data_days: int | None = None
    product_info: str | None = None
    unit_model: str | None = None
    sim: str | None = None
    created_date: datetime | None = None

    @property
    def counted(self) -> bool:
        """On the 3DT invoice and part of the month's figures."""
        return self.on_invoice and self.outcome is not Outcome.INACTIVE_NOT_BILLED


class ActiveFinding(StrEnum):
    """Step 7: why an Active unit is on no invoice and not on the AX side."""

    G4S_INTERNAL = "g4s_internal"
    ROUTES = "routes"
    TEMPLATE = "template"
    STANDBY = "standby"
    ONCE = "once"
    OWN_CATEGORY = "own_category"
    VEHICLE_BILLED_OTHER_SERIAL = "vehicle_billed_other_serial"
    VEHICLE_BILLED_NO_SERIAL = "vehicle_billed_no_serial"
    AX_LINE_NOT_CHARGED = "ax_line_not_charged"
    NOT_INVOICED_ANYWHERE = "not_invoiced_anywhere"


@dataclass(frozen=True)
class ActiveUnitResult:
    device_key: str
    finding: ActiveFinding
    company: str | None
    unit_name: str | None
    category: str | None = None  # key of the own category


@dataclass(frozen=True)
class CustomerResult:
    customer_id: str
    from_ax: bool
    td_devices: int
    ax_devices: int
    outcomes: dict[Outcome, int]
    gap: int  # unexplained - ax_only
    flag: str


@dataclass(frozen=True)
class Reconciliation:
    period: Period
    devices: list[DeviceResult]
    blank_imei_lines: int = 0
    disregarded_devices: int = 0
    active_units: list[ActiveUnitResult] = field(default_factory=list)
    customers: list[CustomerResult] = field(default_factory=list)
    billing_flags: list[BillingFlag] = field(default_factory=list)


@dataclass(frozen=True)
class IntegrityReport:
    failures: dict[str, str]  # check name -> what is wrong, in counts only

    @property
    def passed(self) -> bool:
        return not self.failures


def check_integrity(result: Reconciliation) -> IntegrityReport:
    """The checks that block publishing (plan section 2). They report; they never raise."""
    failures: dict[str, str] = {}
    keys = Counter(d.device_key for d in result.devices)
    if (twice := sum(1 for n in keys.values() if n > 1)) > 0:
        failures["one_outcome_per_device"] = f"{twice} devices appear more than once"
    on_invoice = [d for d in result.devices if d.on_invoice]
    counted = sum(1 for d in on_invoice if d.outcome is not Outcome.AX_ONLY)
    if counted != len(on_invoice):
        failures["3dt_devices_add_up"] = (
            f"matched plus every category is {counted}, 3DT devices are {len(on_invoice)}"
        )
    device_totals = Counter(
        d.outcome for d in result.devices if d.outcome is not Outcome.INACTIVE_NOT_BILLED
    )
    customer_totals: Counter[Outcome] = Counter()
    for row in result.customers:
        customer_totals.update(row.outcomes)
    if +customer_totals != +device_totals:
        failures["customers_sum_to_devices"] = "customer rows do not add up to the device rows"
    return IntegrityReport(failures)


@dataclass
class _TdDevice:
    company: str | None
    unit_name: str | None
    invoice_no: str | None
    region: str
    services: set[str] = field(default_factory=set)


@dataclass
class _AxDevice:
    first: AxLine
    entities: list[str] = field(default_factory=list)
    products: list[str] = field(default_factory=list)


def company_key(name: str) -> str:
    """A company name as the mapping queue stores it: trimmed, upper-cased, runs of spaces
    made one."""
    return " ".join(name.split()).upper()


def _key(text: str | None) -> str | None:
    if text is None:
        return None
    return device_key(text) or None


GREECE_SHARE = 0.5  # an invoice is Greek when more than half its IMEIs are in the unit listing


def _region(invoice: InvoiceFile, listed: set[str]) -> str:
    keys = {k for line in invoice.lines if (k := _key(line.imei)) is not None}
    in_listing = len(keys & listed)
    return "greece" if keys and in_listing / len(keys) > GREECE_SHARE else "international"


def _td_side(
    invoices: Sequence[InvoiceFile], rules: RuleSet, listed: set[str]
) -> tuple[dict[str, _TdDevice], int, set[str]]:
    """Step 1. Lines of disregarded companies are dropped before devices are built."""
    devices: dict[str, _TdDevice] = {}
    blank = 0
    dropped: set[str] = set()
    for invoice in invoices:
        region = _region(invoice, listed)
        for line in invoice.lines:
            key = _key(line.imei)
            if key is None:
                blank += 1
                continue
            if rules.is_disregarded(line.company or ""):
                dropped.add(key)
                continue
            device = devices.get(key)
            if device is None:
                device = devices[key] = _TdDevice(
                    line.company, line.unit_name, line.invoice, region
                )
            device.company = line.company  # the last line's company wins, as in monthly_recon.py
            if line.service_name:
                device.services.add(line.service_name)
    return devices, blank, dropped - devices.keys()


def _ax_side(ax: AxFile, period: Period) -> tuple[dict[str, _AxDevice], set[str], set[str]]:
    """Step 2. Returns the AX side, the serials whose charged lines all ended before the period,
    and the serials with a charged line that starts after it (and none active)."""
    side: dict[str, _AxDevice] = {}
    inactive: set[str] = set()
    future: set[str] = set()
    for line in ax.lines:
        key = _key(line.serial)
        if key is None or line.line_property != CHARGE:
            continue
        if not is_active_in(period, line.service_start, line.service_end):
            inactive.add(key)
            if line.service_start is not None and line.service_start > period.end:
                future.add(key)
            continue
        device = side.get(key)
        if device is None:
            device = side[key] = _AxDevice(line)
        if line.ax_entity not in device.entities:
            device.entities.append(line.ax_entity)
        if line.product and line.product not in device.products:
            device.products.append(line.product)
    not_started = future - side.keys()
    return side, inactive - side.keys() - not_started, not_started


def _with(
    key: str, outcome: Outcome, td: _TdDevice | None, axd: _AxDevice | None, **kw: object
) -> DeviceResult:
    values: dict[str, object] = {"device_key": key, "outcome": outcome}
    if td is not None:
        values |= {
            "on_invoice": True,
            "td_region": td.region,
            "td_company": td.company,
            "td_unit_name": td.unit_name,
            "td_services": tuple(sorted(td.services)),
            "td_invoice_no": td.invoice_no,
        }
    if axd is not None:
        values |= {
            "on_ax": True,
            "ax_billing_customer_code": axd.first.billing_customer_code,
            "ax_billing_customer_name": axd.first.billing_customer_name,
            "ax_vehicle": axd.first.vehicle_plate,
            "ax_entities": tuple(axd.entities),
            "ax_products": tuple(axd.products),
        }
    return DeviceResult(**values | kw)  # type: ignore[arg-type]


RULE_OUTCOME = {
    Category.ROUTES: Outcome.ROUTES,
    Category.TEMPLATE: Outcome.TEMPLATE,
    Category.STANDBY: Outcome.STANDBY,
    Category.ONCE: Outcome.ONCE,
}
_BRACKETED = re.compile(r"\(.*?\)")
_PLATE = re.compile(r"([A-Z]{2,3})[\s\-]*(\d{3,4})")


def unit_name_keys(unit_name: str | None) -> set[str]:
    """Vehicle keys of a 3DT unit name: as written and with bracketed text removed."""
    if unit_name is None:
        return set()
    keys = {vehicle_key(unit_name), vehicle_key(_BRACKETED.sub("", unit_name))}
    return {k for k in keys if k}


def plate(text: str | None) -> str | None:
    """A Greek-style plate (2-3 letters, 3-4 digits) anywhere in the text; for probable_swap."""
    if text is None:
        return None
    match = _PLATE.search(latin(text))
    return match[1] + match[2] if match else None


def _union(sets: Iterable[set[str]]) -> set[str]:
    return set().union(*sets)


def reconcile(
    *,
    invoices: Sequence[InvoiceFile],
    ax: AxFile,
    units: UnitListing,
    rules: RuleSet,
    period: Period,
    customer_map: Mapping[str, str] | None = None,
    regions: Mapping[str, str] | None = None,
) -> Reconciliation:
    """customer_map: confirmed 3DT company -> AX billing code, keyed by company_key().
    regions: device key -> the region of its distributor, for the rules (ADR 0018)."""
    unit_rows: dict[str, Unit] = {}
    for row in units.units:
        unit_key = _key(row.identifier)
        if unit_key is not None:
            unit_rows.setdefault(unit_key, row)  # the first row wins, as in monthly_recon.py
    td, blank, disregarded = _td_side(invoices, rules, set(unit_rows))
    ax_side, ended, not_started = _ax_side(ax, period)
    outcome: dict[str, Outcome] = {}
    reason: dict[str, str] = {}

    # Step 3: join on the device key.
    for key in td:
        if key in ax_side:
            outcome[key] = Outcome.MATCHED_ID
        elif key in ended:
            outcome[key] = Outcome.ENDED_LINE_STILL_INVOICED
        else:
            outcome[key] = Outcome.UNEXPLAINED
            if key in not_started:
                reason[key] = "ax_line_not_started"
    ax_only = [key for key in ax_side if key not in td]
    for key in ax_only:
        outcome[key] = Outcome.AX_ONLY

    # Step 8, this early because rules can test the customer: a 3DT device without an AX line takes
    # the AX customer its company is most often matched to by id (ties: lowest code); otherwise
    # its 3DT company.
    pairs = Counter(
        (td[key].company, ax_side[key].first.billing_customer_code)
        for key in td
        if outcome[key] is Outcome.MATCHED_ID and ax_side[key].first.billing_customer_code
    )
    company_customer: dict[str | None, str] = {}
    for (company, code), _ in sorted(pairs.items(), key=lambda p: (-p[1], p[0][1] or "")):
        if code is not None:
            company_customer.setdefault(company, code)
    # A confirmed mapping (Phase 7 mapping queue) wins over the most-often-matched guess.
    if customer_map:
        companies = {d.company for d in td.values()} | {u.company for u in unit_rows.values()}
        for company in companies:
            mapped = customer_map.get(company_key(company)) if company else None
            if mapped is not None:
                company_customer[company] = mapped
    # A customer's name, as app.db.results.customer_names shows it: the last in sort order.
    customer_name: dict[str, str] = {}
    for d in ax_side.values():
        code, name = d.first.billing_customer_code, (d.first.billing_customer_name or "").strip()
        if code is not None and name:
            customer_name[code] = max(name, customer_name.get(code, ""))

    def facts(key: str) -> Facts:
        """What the rules can test. The company is the invoice's, or the listing's for a unit that
        is on neither side."""
        unit = unit_rows.get(key)
        device, axd = td.get(key), ax_side.get(key)
        company = device.company if device is not None else None
        if device is None and axd is None and unit is not None:
            company = unit.company
        code = axd.first.billing_customer_code if axd is not None else None
        if code is None:
            code = company_customer.get(company)
        customer = company if code is None else customer_name.get(code, code)
        found: dict[FieldName, Iterable[str | None]] = {
            "3dt_company": (company,),
            "customer": (customer,),
            "service": device.services if device is not None else (),
            "ax_product": axd.products if axd is not None else (),
            "distributor_region": ((regions or {}).get(key),),
            "serial": (key,),
            "3dt_serial": (key,) if device is not None else (),
            "ax_serial": (key,) if axd is not None else (),
        }
        if unit is not None:
            found |= {
                "product": (unit.product_info,),
                "unit_group": (unit.unit_group,),
                "tags": (unit.tags,),
                "unit_status": (unit.status,),
            }
        return {name: tuple(v for v in values if v) for name, values in found.items()}

    # Step 4: rules, in plan order, on what is left of the 3DT side.
    for key in td:
        if outcome[key] is Outcome.UNEXPLAINED:
            category = rules.classify(facts(key), period)
            if category is not None:
                outcome[key] = RULE_OUTCOME[category]
    td_only = [key for key in td if outcome[key] is Outcome.UNEXPLAINED]

    # Step 5: second review by vehicle. Every set is built before any device moves.
    names = {key: unit_name_keys(device.unit_name) for key, device in td.items()}
    ax_vehicle = {key: vehicle_key(d.first.vehicle_plate or "") for key, d in ax_side.items()}
    ax_only_names = {ax_vehicle[key] for key in ax_only} - {None}
    ax_any_names = set(ax_vehicle.values()) - {None}
    no_serial_names = {
        vehicle_key(line.vehicle_plate or "")
        for line in ax.lines
        if _key(line.serial) is None
        and line.line_property == CHARGE
        and is_active_in(period, line.service_start, line.service_end)
    } - {None}
    td_only_names = _union(names[key] for key in td_only)
    td_any_names = _union(names.values())
    swaps = _probable_swaps(td, ax_side, td_only, ax_only)
    for key in td_only:
        if names[key] & ax_only_names:
            reason[key] = "vehicle_on_ax_only_serial"
        elif names[key] & ax_any_names:
            reason[key] = "vehicle_on_other_serial"
        elif names[key] & no_serial_names:
            reason[key] = "vehicle_on_line_without_serial"
        else:
            continue
        outcome[key] = Outcome.MATCHED_VEHICLE
    for key in ax_only:
        if ax_vehicle[key] in td_only_names:
            outcome[key] = Outcome.MATCHED_VEHICLE
            reason[key] = "vehicle_on_3dt_only_device"
        elif ax_vehicle[key] in td_any_names:
            reason[key] = "vehicle_on_other_3dt_device"

    # What is still unexplained: an Inactive unit that AX does not bill needs no follow-up, unless
    # its AX line is still to start (ADR 0015).
    on_any_ax_line = {k for line in ax.lines if (k := _key(line.serial)) is not None}
    for key in td_only:
        if outcome[key] is not Outcome.UNEXPLAINED or key in not_started:
            continue
        if key in on_any_ax_line:
            reason[key] = "ax_line_not_charged"
        if key in unit_rows and (unit_rows[key].status or "").strip() == "Inactive":
            outcome[key] = Outcome.INACTIVE_NOT_BILLED
            swaps.discard(key)

    # Own categories, last, so that none can change a match or the 3DT devices (ADR 0016). A device
    # without a match is explained by its category; any other result stays, beside the category.
    category_of: dict[str, str] = {}
    if rules.own:
        for key in outcome:
            has_match = outcome[key] not in (Outcome.UNEXPLAINED, Outcome.AX_ONLY)
            own = rules.own_category(facts(key), period, has_match=has_match, on_invoice=key in td)
            if own is None:
                continue
            category_of[key] = own
            if not has_match:
                outcome[key] = Outcome.OWN_CATEGORY
                swaps.discard(key)

    # Step 6: split what is left by whether the 3DT company is billed in AX at all.
    in_ax = {
        td[key].company
        for key in td
        if outcome[key] in (Outcome.MATCHED_ID, Outcome.MATCHED_VEHICLE)
    }
    group = {
        key: "company_in_ax" if td[key].company in in_ax else "company_not_in_ax"
        for key in td
        if outcome[key] is Outcome.UNEXPLAINED
    }

    devices = [
        _with(
            key,
            outcome[key],
            td.get(key),
            ax_side.get(key),
            review_reason=reason.get(key),
            probable_swap=key in swaps,
            unexplained_group=group.get(key),
            category=category_of.get(key),
            **_customer(key, td, ax_side, company_customer),
            **_unit_fields(unit_rows.get(key)),
        )
        for key in [*td, *ax_only]
    ]

    # Step 7: Active units on no invoice line (disregarded lines included) and not on the AX side.
    active_units = []
    for key, row in unit_rows.items():
        if (row.status or "").strip() != "Active" or key in td or key in disregarded:
            continue
        if key in ax_side:
            continue
        company = row.company or ""
        category = rules.classify(facts(key), period)
        own = None
        unit_names = unit_name_keys(row.unit_name)
        if rules.is_disregarded(company):
            found = ActiveFinding.G4S_INTERNAL
        elif category is not None:
            found = ActiveFinding(category.value)
        elif own := rules.own_category(facts(key), period, has_match=False, on_invoice=False):
            found = ActiveFinding.OWN_CATEGORY
        elif unit_names & ax_any_names:
            found = ActiveFinding.VEHICLE_BILLED_OTHER_SERIAL
        elif unit_names & no_serial_names:
            found = ActiveFinding.VEHICLE_BILLED_NO_SERIAL
        elif key in on_any_ax_line:
            found = ActiveFinding.AX_LINE_NOT_CHARGED
        else:
            found = ActiveFinding.NOT_INVOICED_ANYWHERE
        active_units.append(ActiveUnitResult(key, found, row.company, row.unit_name, own))

    return Reconciliation(
        period,
        devices,
        blank,
        len(disregarded),
        active_units,
        roll_up(devices),
        billing_flags(ax, period),
    )


def _customer(
    key: str,
    td: dict[str, _TdDevice],
    ax_side: dict[str, _AxDevice],
    company_customer: dict[str | None, str],
) -> dict[str, object]:
    code = ax_side[key].first.billing_customer_code if key in ax_side else None
    if code is None and key in td:
        code = company_customer.get(td[key].company)
    if code is not None:
        return {"customer_id": code, "customer_from_ax": True}
    return {"customer_id": td[key].company or "" if key in td else "", "customer_from_ax": False}


_QUIET_FLAGS = (
    (Outcome.ROUTES, "routes"),
    (Outcome.TEMPLATE, "template"),
    (Outcome.STANDBY, "standby"),
    (Outcome.ONCE, "once"),
    (Outcome.OWN_CATEGORY, "own_category"),
    (Outcome.MATCHED_VEHICLE, "matched_vehicle"),
)


def roll_up(devices: Sequence[DeviceResult]) -> list[CustomerResult]:
    """Customer rows from device rows; the flags follow monthly_recon.py. Inactive units that AX
    does not bill are in no row."""
    by_customer: dict[tuple[str, bool], list[DeviceResult]] = {}
    for device in devices:
        if device.outcome is Outcome.INACTIVE_NOT_BILLED:
            continue
        by_customer.setdefault((device.customer_id, device.customer_from_ax), []).append(device)
    rows = []
    for (customer_id, from_ax), group in by_customer.items():
        outcomes = dict(Counter(d.outcome for d in group))
        unexplained = outcomes.get(Outcome.UNEXPLAINED, 0)
        ax_only = outcomes.get(Outcome.AX_ONLY, 0)
        gap = unexplained - ax_only
        if gap > 0:
            flag = "3dt_bills_more"
        elif gap < 0:
            flag = "ax_bills_more"
        elif unexplained or ax_only:
            flag = "same_count_different_units"
        else:
            flag = next((name for o, name in _QUIET_FLAGS if outcomes.get(o)), "ok")
        rows.append(
            CustomerResult(
                customer_id,
                from_ax,
                td_devices=sum(d.on_invoice for d in group),
                ax_devices=sum(d.on_ax for d in group),
                outcomes=outcomes,
                gap=gap,
                flag=flag,
            )
        )
    return rows


def _unit_fields(row: Unit | None) -> dict[str, object]:
    if row is None:
        return {}
    return {
        "unit_status": (row.status or "").strip() or None,
        "last_data_days": row.last_data_elapsed_days,
        "product_info": row.product_info,
        "unit_model": row.unit_model,
        "sim": row.unit_sim,
        "created_date": row.created_date,
    }


def _probable_swaps(
    td: dict[str, _TdDevice], ax_side: dict[str, _AxDevice], td_only: list[str], ax_only: list[str]
) -> set[str]:
    td_plates = {key: plate(td[key].unit_name) for key in td_only}
    ax_plates = {key: plate(ax_side[key].first.vehicle_plate) for key in ax_only}
    on_ax = set(ax_plates.values()) - {None}
    on_td = set(td_plates.values()) - {None}
    return {k for k, p in td_plates.items() if p in on_ax} | {
        k for k, p in ax_plates.items() if p in on_td
    }
