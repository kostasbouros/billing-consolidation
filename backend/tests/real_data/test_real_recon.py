"""The engine on the real November 2026 files. Owner's machine only: `pytest -m real_data`.

Expected values are the owner's totals in real_recon_2026-11.json, made with the owner's own
script from the definitions in docs/specs/phase-2.json (README section 5); never from the engine.
"""

import json
import time
from collections import Counter
from pathlib import Path

import pytest

from app.imports.ax import AxFile
from app.imports.invoice import InvoiceFile
from app.imports.parse import parse_file
from app.imports.units import UnitListing
from app.recon.engine import Reconciliation, check_integrity, reconcile
from app.recon.period import Period
from app.recon.rules import load_rule_files
from tests.real_data.test_real_files import real_file

pytestmark = pytest.mark.real_data

HERE = Path(__file__).resolve().parent
EXPECTED = HERE / "real_recon_2026-11.json"
RULES = HERE.parents[0] / "fixtures" / "rules"
RUN_TARGET_S = 120


@pytest.fixture(scope="module")
def expected() -> dict[str, object]:
    if not EXPECTED.exists():
        pytest.skip(f"{EXPECTED.name} not supplied yet (README section 5)")
    data: dict[str, object] = json.loads(EXPECTED.read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def result() -> Reconciliation:
    invoice = parse_file(real_file("Mobility Invoice_27032*.xlsx"))
    ax = parse_file(real_file("12.Συμφωνίες 14-12-2026*.xlsx"))
    units = parse_file(real_file("Mobility Units - 26_11_2026*.xlsx"))
    assert isinstance(invoice, InvoiceFile)
    assert isinstance(ax, AxFile)
    assert isinstance(units, UnitListing)
    start = time.perf_counter()
    run = reconcile(
        invoices=[invoice],
        ax=ax,
        units=units,
        rules=load_rule_files(RULES),
        period=Period.parse("2026-11"),
    )
    seconds = time.perf_counter() - start
    print(f"\nreconcile: {seconds:.1f} s (target {RUN_TARGET_S} s for a whole run)")
    return run


def _section(expected: dict[str, object], name: str) -> dict[str, int]:
    if name not in expected:
        pytest.skip(f"section {name} not in {EXPECTED.name}")
    value = expected[name]
    assert isinstance(value, dict)
    return value


def test_3dt_devices_by_outcome(result: Reconciliation, expected: dict[str, object]) -> None:
    got = Counter(d.outcome.value for d in result.devices if d.on_invoice)
    assert dict(got) == _section(expected, "td_outcomes")


def test_ax_side_devices_by_outcome(result: Reconciliation, expected: dict[str, object]) -> None:
    got = Counter(d.outcome.value for d in result.devices if d.on_ax)
    assert dict(got) == _section(expected, "ax_outcomes")


def test_unexplained_split(result: Reconciliation, expected: dict[str, object]) -> None:
    got = Counter(
        f"{d.unexplained_group}|{d.unit_status or 'not_in_listing'}"
        for d in result.devices
        if d.unexplained_group
    )
    assert dict(got) == _section(expected, "unexplained_split")


def test_active_units(result: Reconciliation, expected: dict[str, object]) -> None:
    got = Counter(u.finding.value for u in result.active_units)
    assert dict(got) == _section(expected, "active_units")


def test_billing_flags(result: Reconciliation, expected: dict[str, object]) -> None:
    got = Counter(f.kind for f in result.billing_flags)
    assert dict(got) == _section(expected, "billing_flags")


def test_integrity(result: Reconciliation) -> None:
    report = check_integrity(result)
    assert report.passed, report.failures
