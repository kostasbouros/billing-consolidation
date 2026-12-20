"""Hand-built parser rows for engine tests. Every field not given is blank."""

from dataclasses import fields
from datetime import UTC, date, datetime
from typing import Any

from app.imports.ax import AxFile, AxLine
from app.imports.invoice import InvoiceFile, InvoiceLine
from app.imports.units import Unit, UnitListing
from app.recon.period import Period
from app.recon.rules import Category, Pattern, RuleSet

NOV = Period.parse("2026-11")
NO_END = date(1900, 1, 1)
CHARGE = "ΧΡΕΩΣΗ"
NO_CHARGE = "ΜΗ_ΧΡΕΩΣΗ"


def _blank(cls: type, **given: Any) -> Any:
    values = {f.name: None for f in fields(cls)}
    values.update(given)
    return cls(**values)


def inv(imei: str | None, company: str = "ACME", unit: str | None = None, **kw: Any) -> InvoiceLine:
    kw.setdefault("source_row", 2)
    kw.setdefault("invoice", "27032")
    kw.setdefault("service_name", "Google")
    return _blank(InvoiceLine, imei=imei, company=company, unit_name=unit, **kw)  # type: ignore[no-any-return]


def ax(
    serial: str | None,
    *,
    charge: str = CHARGE,
    start: date | None = date(2024, 1, 1),
    end: date | None = NO_END,
    customer: str = "C1",
    vehicle: str | None = None,
    sheet: str = "41",
    **kw: Any,
) -> AxLine:
    kw.setdefault("source_row", 2)
    kw.setdefault("billing_frequency", "Μηνιαίο")
    return _blank(  # type: ignore[no-any-return]
        AxLine,
        ax_entity=sheet,
        ax_entity_label=None,
        serial=serial,
        line_property=charge,
        service_start=start,
        service_end=end,
        billing_customer_code=customer,
        billing_customer_name=f"Customer {customer}",
        vehicle_plate=vehicle,
        **kw,
    )


def unit(
    identifier: str | None, status: str = "Active", company: str = "ACME", name: str | None = None
) -> Unit:
    return _blank(  # type: ignore[no-any-return]
        Unit, source_row=5, identifier=identifier, status=status, company=company, unit_name=name
    )


def invoice_file(*lines: InvoiceLine) -> InvoiceFile:
    return InvoiceFile(period="2026-11", lines=list(lines), issues=[])


def ax_file(*lines: AxLine) -> AxFile:
    return AxFile(lines=list(lines), issues=[])


def listing(*units: Unit) -> UnitListing:
    return UnitListing(
        snapshot_at=datetime(2026, 11, 26, 9, 2, tzinfo=UTC), units=list(units), issues=[]
    )


def rules(**patterns: str) -> RuleSet:
    """rules(routes='^XPO') etc.; G4S and G4S DEMO COMPANY are always disregarded."""
    return RuleSet(
        disregarded=frozenset({"G4S", "G4S DEMO COMPANY"}),
        patterns={Category(k): (Pattern.compile(v, Category(k)),) for k, v in patterns.items()},
    )
