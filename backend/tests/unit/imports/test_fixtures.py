"""The parsers on the anonymised November 2026 fixtures.

Expected values are written by hand from tests/fixtures/EXPECTED.md. They come from
tools/real_counts.py run on the fixtures and a separate raw-cell count; never from these parsers.
"""

from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from app.imports.ax import AxFile, AxLine, parse_ax
from app.imports.invoice import InvoiceFile
from app.imports.keys import device_key
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from app.imports.workbook import read_workbook

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
CHARGE = "ΧΡΕΩΣΗ"
NO_CHARGE = "ΜΗ_ΧΡΕΩΣΗ"
NO_END = date(1900, 1, 1)


@pytest.fixture(scope="module")
def invoice() -> InvoiceFile:
    result = parse_file(FIXTURES / "invoice_3dt.xlsx")
    assert isinstance(result, InvoiceFile)
    return result


@pytest.fixture(scope="module")
def ax() -> AxFile:
    result = parse_file(FIXTURES / "ax.xlsx")
    assert isinstance(result, AxFile)
    return result


@pytest.fixture(scope="module")
def units() -> UnitListing:
    result = parse_file(FIXTURES / "unit_listing.xlsx")
    assert isinstance(result, UnitListing)
    return result


def keys(values: list[str | None]) -> set[str]:
    return {device_key(v) for v in values if v}


def charged(lines: list[AxLine]) -> set[str]:
    return keys([x.serial for x in lines if x.line_property == CHARGE])


# ---- 3DT invoice ------------------------------------------------------------------------


def test_invoice_counts(invoice: InvoiceFile) -> None:
    assert invoice.period == "2026-11"
    assert len(invoice.lines) == 311
    assert sum(1 for x in invoice.lines if x.imei is None) == 10
    assert len(keys([x.imei for x in invoice.lines])) == 169
    assert Counter(x.service_name for x in invoice.lines) == {
        "Google": 132,
        "Ultimate": 129,
        "SVR": 24,
        "Advanced": 12,
        "Base": 11,
        "Media Enabled": 3,
    }
    assert len({x.company for x in invoice.lines}) == 107
    assert {x.invoice for x in invoice.lines} == {"27032"}
    assert invoice.issues == []


# ---- AX ---------------------------------------------------------------------------------


def test_ax_counts_per_sheet(ax: AxFile) -> None:
    for sheet, rows, charge, no_charge, serials, blank in (
        ("41", 130, 129, 1, 74, 6),
        ("49", 103, 100, 3, 96, 2),
    ):
        lines = [x for x in ax.lines if x.ax_entity == sheet]
        assert len(lines) == rows, sheet
        assert Counter(x.line_property for x in lines) == {CHARGE: charge, NO_CHARGE: no_charge}
        assert len(keys([x.serial for x in lines])) == serials, sheet
        assert sum(1 for x in lines if x.serial is None) == blank, sheet


def test_ax_counts_across_both_sheets(ax: AxFile) -> None:
    on_41 = keys([x.serial for x in ax.lines if x.ax_entity == "41"])
    on_49 = keys([x.serial for x in ax.lines if x.ax_entity == "49"])
    charge_lines = [x for x in ax.lines if x.line_property == CHARGE]
    ends = [x.service_end for x in charge_lines if x.service_end and x.service_end != NO_END]
    customers: dict[str, set[str | None]] = {}
    for x in charge_lines:
        if x.serial:
            customers.setdefault(device_key(x.serial), set()).add(x.billing_customer_code)

    assert len(ax.lines) == 233
    assert ax.issues == []  # no duplicate (Συμφωνία, Αρ.Γρ.) and no unknown column
    assert len(on_41 & on_49) == 34
    assert len(on_41 | on_49) == 136
    assert len(charged(ax.lines)) == 132
    assert len((on_41 | on_49) - charged(ax.lines)) == 4
    assert sum(1 for e in ends if e < date(2026, 11, 1)) == 15
    assert sum(1 for e in ends if e < date(2026, 12, 1)) == 18
    assert sum(1 for x in charge_lines if x.service_end == NO_END) == 211
    assert sum(1 for c in customers.values() if len(c) > 1) == 4


def test_reading_only_the_first_ax_sheet_loses_devices() -> None:
    sheets = read_workbook(FIXTURES / "ax.xlsx")

    first_only = parse_ax(sheets[:1], file_name="ax.xlsx")

    assert len(charged(first_only.lines)) != 132


# ---- unit listing -----------------------------------------------------------------------


def test_unit_listing_counts(units: UnitListing) -> None:
    ids = Counter(device_key(u.identifier) for u in units.units if u.identifier)

    assert units.snapshot_at == datetime(2026, 11, 26, 9, 2, tzinfo=UTC)
    assert len(units.units) == 187
    assert sum(1 for u in units.units if u.identifier is None) == 2
    assert len(ids) == 177
    assert sum(1 for n in ids.values() if n > 1) == 8
    assert sum(n for n in ids.values() if n > 1) == 16
    assert Counter(u.status for u in units.units) == {"Active": 149, "Inactive": 38}
    assert [i.code for i in units.issues] == ["unit_duplicate_identifier"] * 8


def test_unit_listing_values_are_cleaned(units: UnitListing) -> None:
    assert all(
        u.product_type is None or u.product_type == u.product_type.strip() for u in units.units
    )
    assert any(u.last_data_elapsed_days is not None for u in units.units)


# ---- overlaps ---------------------------------------------------------------------------


def test_overlaps(invoice: InvoiceFile, ax: AxFile, units: UnitListing) -> None:
    inv = keys([x.imei for x in invoice.lines])
    chg = charged(ax.lines)
    lst = keys([u.identifier for u in units.units])
    active = keys([u.identifier for u in units.units if u.status == "Active"])

    assert len(inv & chg) == 111
    assert len(inv & lst) == 164
    assert len(chg & lst) == 113
    assert len(inv & chg & lst) == 111
    assert len(inv - lst) == 5
    assert len(active - inv - chg) == 9
