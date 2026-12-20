"""The parsers on the real November 2026 files. Owner's machine only: `pytest -m real_data`.

Expected values are the owner's counts (tests/real_data/README.md, section 4), written here
by hand. Set REAL_DATA_DIR if the files are not in the repository's data/ folder.
"""

import os
import time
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

pytestmark = pytest.mark.real_data

DATA = Path(os.environ.get("REAL_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
CHARGE = "ΧΡΕΩΣΗ"
NO_CHARGE = "ΜΗ_ΧΡΕΩΣΗ"
NO_END = date(1900, 1, 1)


def real_file(pattern: str) -> Path:
    found = sorted(DATA.glob(pattern))
    if not found:
        pytest.skip(f"no file matching {pattern} in {DATA}")
    return found[0]


def timed_parse(path: Path) -> object:
    start = time.perf_counter()
    result = parse_file(path)
    print(f"\n{path.name}: parsed in {time.perf_counter() - start:.1f} s")
    return result


@pytest.fixture(scope="module")
def invoice() -> InvoiceFile:
    result = timed_parse(real_file("Mobility Invoice_27032*.xlsx"))
    assert isinstance(result, InvoiceFile)
    return result


@pytest.fixture(scope="module")
def ax_path() -> Path:
    return real_file("12.Συμφωνίες 14-12-2026*.xlsx")


@pytest.fixture(scope="module")
def ax(ax_path: Path) -> AxFile:
    result = timed_parse(ax_path)
    assert isinstance(result, AxFile)
    return result


@pytest.fixture(scope="module")
def units() -> UnitListing:
    result = timed_parse(real_file("Mobility Units - 26_11_2026*.xlsx"))
    assert isinstance(result, UnitListing)
    return result


def keys(values: list[str | None]) -> set[str]:
    return {device_key(v) for v in values if v}


def charged(lines: list[AxLine]) -> set[str]:
    return keys([x.serial for x in lines if x.line_property == CHARGE])


def test_invoice_counts(invoice: InvoiceFile) -> None:
    assert invoice.period == "2026-11"
    assert len(invoice.lines) == 30_792
    assert sum(1 for x in invoice.lines if x.imei is None) == 10
    assert len(keys([x.imei for x in invoice.lines])) == 17_776
    assert Counter(x.service_name for x in invoice.lines) == {
        "Google": 12_822,
        "Ultimate": 11_853,
        "SVR": 2_782,
        "Advanced": 1_884,
        "Base": 1_277,
        "Media Enabled": 174,
    }
    assert len({x.company for x in invoice.lines}) == 3_980
    assert {x.invoice for x in invoice.lines} == {"27032"}
    assert invoice.issues == []


def test_ax_counts_per_sheet(ax: AxFile) -> None:
    for sheet, rows, charge, no_charge, serials, blank in (
        ("41", 17_207, 17_027, 180, 9_757, 1_186),
        ("49", 13_769, 13_466, 303, 12_485, 753),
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
    all_ends = [x.service_end for x in ax.lines if x.service_end and x.service_end != NO_END]
    customers: dict[str, set[str | None]] = {}
    for x in charge_lines:
        if x.serial:
            customers.setdefault(device_key(x.serial), set()).add(x.billing_customer_code)

    assert len(ax.lines) == 30_976
    assert ax.issues == []
    assert len(on_41 & on_49) == 4_218
    assert len(on_41 | on_49) == 18_024
    assert len(charged(ax.lines)) == 17_909
    assert len((on_41 | on_49) - charged(ax.lines)) == 115
    assert sum(1 for e in ends if e < date(2026, 11, 1)) == 881
    assert sum(1 for e in ends if e < date(2026, 12, 1)) == 888
    assert sum(1 for e in all_ends if e < date(2026, 12, 1)) == 1_103
    assert sum(1 for x in charge_lines if x.service_end == NO_END) == 29_543
    assert sum(1 for c in customers.values() if len(c) > 1) == 10


def test_reading_only_the_first_ax_sheet_loses_devices(ax_path: Path) -> None:
    first_only = parse_ax(read_workbook(ax_path)[:1], file_name=ax_path.name)

    assert len(charged(first_only.lines)) < 17_909


def test_unit_listing_counts(units: UnitListing) -> None:
    ids = Counter(device_key(u.identifier) for u in units.units if u.identifier)
    issues = Counter(i.code for i in units.issues)

    assert units.snapshot_at == datetime(2026, 11, 26, 9, 2, tzinfo=UTC)
    assert len(units.units) == 24_700
    assert sum(1 for u in units.units if u.identifier is None) == 55
    assert len(ids) == 24_595
    assert sum(1 for n in ids.values() if n > 1) == 47
    assert sum(n for n in ids.values() if n > 1) == 97
    # One issue per extra row: 97 rows over 47 Identifiers.
    assert issues["unit_duplicate_identifier"] == 97 - 47
    assert Counter(u.status for u in units.units) == {"Active": 16_859, "Inactive": 7_841}
    assert all(i.severity != "error" for i in units.issues)
    assert set(issues) <= {"unit_duplicate_identifier", "not_a_date", "not_elapsed_time"}


def test_overlaps(invoice: InvoiceFile, ax: AxFile, units: UnitListing) -> None:
    inv = keys([x.imei for x in invoice.lines])
    chg = charged(ax.lines)
    lst = keys([u.identifier for u in units.units])
    active = keys([u.identifier for u in units.units if u.status == "Active"])

    assert len(inv & chg) == 15_782
    assert len(inv & lst) == 17_738
    assert len(chg & lst) == 16_089
    assert len(inv & chg & lst) == 15_782
    assert len(inv - lst) == 38
    assert len(active - inv - chg) == 100
