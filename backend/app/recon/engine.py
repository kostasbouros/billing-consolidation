"""One reconciliation of a period: plan section 2, steps 1 to 8 and 10 (step 9 is Phase 9).

Pure function of its inputs. Messages and logs never carry IMEIs, plates or names.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.imports.ax import AxFile, AxLine
from app.imports.invoice import InvoiceFile
from app.imports.keys import GREEK_TO_LATIN, device_key, vehicle_key
from app.imports.units import Unit, UnitListing
from app.recon.period import Period, is_active_in
from app.recon.rules import Category, RuleSet

CHARGE = "ΧΡΕΩΣΗ"


class Outcome(StrEnum):
    MATCHED_ID = "matched_id"
    MATCHED_VEHICLE = "matched_vehicle"
    ROUTES = "routes"
    TEMPLATE = "template"
    STANDBY = "standby"
    ONCE = "once"
    ENDED_LINE_STILL_INVOICED = "ended_line_still_invoiced"
    UNEXPLAINED = "unexplained"
    AX_ONLY = "ax_only"


@dataclass(frozen=True)
class DeviceResult:
    device_key: str
    outcome: Outcome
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
    unit_status: str | None = None  # None: not in the unit listing
    last_data_days: int | None = None
    product_info: str | None = None
    unit_model: str | None = None
    sim: str | None = None
    created_date: datetime | None = None


class ActiveFinding(StrEnum):
    """Step 7: why an Active unit is on no invoice and not on the AX side."""

    G4S_INTERNAL = "g4s_internal"
    ROUTES = "routes"
    TEMPLATE = "template"
    STANDBY = "standby"
    ONCE = "once"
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


@dataclass(frozen=True)
class Reconciliation:
    period: Period
    devices: list[DeviceResult]
    blank_imei_lines: int = 0
    disregarded_devices: int = 0
    active_units: list[ActiveUnitResult] = field(default_factory=list)


@dataclass
class _TdDevice:
    company: str | None
    unit_name: str | None
    invoice_no: str | None
    services: set[str] = field(default_factory=set)


@dataclass
class _AxDevice:
    first: AxLine
    entities: list[str] = field(default_factory=list)
    products: list[str] = field(default_factory=list)


def _key(text: str | None) -> str | None:
    if text is None:
        return None
    return device_key(text) or None


def _td_side(
    invoices: Sequence[InvoiceFile], rules: RuleSet
) -> tuple[dict[str, _TdDevice], int, set[str]]:
    """Step 1. Lines of disregarded companies are dropped before devices are built."""
    devices: dict[str, _TdDevice] = {}
    blank = 0
    dropped: set[str] = set()
    for line in (line for f in invoices for line in f.lines):
        key = _key(line.imei)
        if key is None:
            blank += 1
            continue
        if rules.is_disregarded(line.company or ""):
            dropped.add(key)
            continue
        device = devices.get(key)
        if device is None:
            device = devices[key] = _TdDevice(line.company, line.unit_name, line.invoice)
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
            "td_company": td.company,
            "td_unit_name": td.unit_name,
            "td_services": tuple(sorted(td.services)),
            "td_invoice_no": td.invoice_no,
        }
    if axd is not None:
        values |= {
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


def _names(unit_name: str | None) -> set[str]:
    """Vehicle keys of a 3DT unit name: as written and with bracketed text removed."""
    if unit_name is None:
        return set()
    keys = {vehicle_key(unit_name), vehicle_key(_BRACKETED.sub("", unit_name))}
    return {k for k in keys if k}


def _plate(text: str | None) -> str | None:
    """A Greek-style plate (2-3 letters, 3-4 digits) anywhere in the text; for probable_swap."""
    if text is None:
        return None
    match = _PLATE.search(text.upper().translate(GREEK_TO_LATIN))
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
) -> Reconciliation:
    td, blank, disregarded = _td_side(invoices, rules)
    unit_rows: dict[str, Unit] = {}
    for row in units.units:
        unit_key = _key(row.identifier)
        if unit_key is not None:
            unit_rows.setdefault(unit_key, row)  # the first row wins, as in monthly_recon.py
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

    # Step 4: rules, in plan order, on what is left of the 3DT side.
    for key, device in td.items():
        if outcome[key] is Outcome.UNEXPLAINED:
            category = rules.classify(device.company or "", period)
            if category is not None:
                outcome[key] = RULE_OUTCOME[category]
    td_only = [key for key in td if outcome[key] is Outcome.UNEXPLAINED]

    # Step 5: second review by vehicle. Every set is built before any device moves.
    names = {key: _names(device.unit_name) for key, device in td.items()}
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
            **_unit_fields(unit_rows.get(key)),
        )
        for key in [*td, *ax_only]
    ]

    # Step 7: Active units on no invoice line (disregarded lines included) and not on the AX side.
    on_any_ax_line = {k for line in ax.lines if (k := _key(line.serial)) is not None}
    active_units = []
    for key, row in unit_rows.items():
        if (row.status or "").strip() != "Active" or key in td or key in disregarded:
            continue
        if key in ax_side:
            continue
        company = row.company or ""
        category = rules.classify(company, period)
        unit_names = _names(row.unit_name)
        if rules.is_disregarded(company):
            found = ActiveFinding.G4S_INTERNAL
        elif category is not None:
            found = ActiveFinding(category.value)
        elif unit_names & ax_any_names:
            found = ActiveFinding.VEHICLE_BILLED_OTHER_SERIAL
        elif unit_names & no_serial_names:
            found = ActiveFinding.VEHICLE_BILLED_NO_SERIAL
        elif key in on_any_ax_line:
            found = ActiveFinding.AX_LINE_NOT_CHARGED
        else:
            found = ActiveFinding.NOT_INVOICED_ANYWHERE
        active_units.append(ActiveUnitResult(key, found, row.company, row.unit_name))

    return Reconciliation(period, devices, blank, len(disregarded), active_units)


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
    td_plates = {key: _plate(td[key].unit_name) for key in td_only}
    ax_plates = {key: _plate(ax_side[key].first.vehicle_plate) for key in ax_only}
    on_ax = set(ax_plates.values()) - {None}
    on_td = set(td_plates.values()) - {None}
    return {k for k, p in td_plates.items() if p in on_ax} | {
        k for k, p in ax_plates.items() if p in on_td
    }
