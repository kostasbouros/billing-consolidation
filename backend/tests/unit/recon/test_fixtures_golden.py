"""The engine on the anonymised November 2026 fixtures.

Expected values are typed by hand from tests/fixtures/EXPECTED.md, section "Phase 2". They come
from a separate raw-cell count checked device by device against manifest.csv; never from the engine.
"""

from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from app.imports.ax import AxFile
from app.imports.invoice import InvoiceFile
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from app.recon.engine import (
    ActiveFinding,
    Outcome,
    Reconciliation,
    check_integrity,
    reconcile,
)
from app.recon.period import Period
from app.recon.rules import DEFAULT_RULES_DIR, load_rule_files

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def _parse(name: str) -> object:
    return parse_file(FIXTURES / name)


@pytest.fixture(scope="module")
def sources() -> tuple[InvoiceFile, AxFile, UnitListing]:
    invoice, ax, units = _parse("invoice_3dt.xlsx"), _parse("ax.xlsx"), _parse("unit_listing.xlsx")
    assert isinstance(invoice, InvoiceFile)
    assert isinstance(ax, AxFile)
    assert isinstance(units, UnitListing)
    return invoice, ax, units


def _run(invoice: InvoiceFile, ax: AxFile, units: UnitListing) -> Reconciliation:
    return reconcile(
        invoices=[invoice],
        ax=ax,
        units=units,
        rules=load_rule_files(DEFAULT_RULES_DIR),
        period=Period.parse("2026-11"),
    )


@pytest.fixture(scope="module")
def result(sources: tuple[InvoiceFile, AxFile, UnitListing]) -> Reconciliation:
    return _run(*sources)


def _td(result: Reconciliation) -> Counter[Outcome]:
    return Counter(d.outcome for d in result.devices if d.on_invoice)


def test_3dt_devices_by_outcome(result: Reconciliation) -> None:
    assert _td(result) == {
        Outcome.MATCHED_ID: 97,
        Outcome.ENDED_LINE_STILL_INVOICED: 13,
        Outcome.ROUTES: 6,
        Outcome.TEMPLATE: 3,
        Outcome.STANDBY: 6,
        Outcome.ONCE: 2,
        Outcome.MATCHED_VEHICLE: 8,
        Outcome.UNEXPLAINED: 22,
        Outcome.INACTIVE_NOT_BILLED: 12,
    }
    assert sum(_td(result).values()) == 169
    assert result.disregarded_devices == 0
    assert result.blank_imei_lines == 10


def test_ax_side_devices_by_outcome(result: Reconciliation) -> None:
    assert Counter(d.outcome for d in result.devices if d.on_ax) == {
        Outcome.MATCHED_ID: 97,
        Outcome.MATCHED_VEHICLE: 7,
        Outcome.AX_ONLY: 12,
    }


def test_vehicle_reasons_and_swaps(result: Reconciliation) -> None:
    reasons = Counter(
        d.review_reason
        for d in result.devices
        if d.outcome is Outcome.MATCHED_VEHICLE and d.on_invoice
    )
    assert reasons == {"vehicle_on_ax_only_serial": 7, "vehicle_on_line_without_serial": 1}
    assert sum(d.probable_swap for d in result.devices) == 14
    assert sum(d.review_reason == "ax_line_not_started" for d in result.devices) == 1
    assert sum(d.review_reason == "ax_line_not_charged" for d in result.devices) == 4


@pytest.mark.parametrize(
    ("key", "outcome"),
    [
        ("868047036382312", Outcome.UNEXPLAINED),  # only line starts 1/12/2026
        ("354192855619040", Outcome.ENDED_LINE_STILL_INVOICED),  # only line ends 31/10/2026
        ("351249503264465", Outcome.MATCHED_ID),  # also invoiced under G4S DEMO COMPANY
        ("861043685665704", Outcome.MATCHED_VEHICLE),  # AX partner of a vehicle match
    ],
)
def test_named_devices(result: Reconciliation, key: str, outcome: Outcome) -> None:
    assert {d.device_key: d.outcome for d in result.devices}[key] is outcome


def test_reading_only_the_first_ax_sheet_breaks_the_golden_matched_count(
    sources: tuple[InvoiceFile, AxFile, UnitListing],
) -> None:
    invoice, ax, units = sources
    first_sheet = replace(ax, lines=[line for line in ax.lines if line.ax_entity == "41"])
    assert _td(_run(invoice, first_sheet, units))[Outcome.MATCHED_ID] != 97


def test_unexplained_split(result: Reconciliation) -> None:
    split = Counter(
        (d.unexplained_group, d.unit_status)
        for d in result.devices
        if d.outcome is Outcome.UNEXPLAINED
    )
    assert split == {
        ("company_in_ax", "Active"): 10,
        ("company_not_in_ax", "Active"): 9,
        ("company_not_in_ax", None): 3,
    }


def test_active_units_check(result: Reconciliation) -> None:
    assert Counter(u.finding for u in result.active_units) == {ActiveFinding.G4S_INTERNAL: 9}


def test_billing_currency(result: Reconciliation) -> None:
    assert result.billing_flags == []


def test_integrity_checks_pass(result: Reconciliation) -> None:
    report = check_integrity(result)
    assert report.passed, report.failures
