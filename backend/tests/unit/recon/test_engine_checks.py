"""Step 10 (billing currency) and the integrity checks that block publishing."""

from dataclasses import replace
from datetime import date
from typing import Any

from app.recon.engine import Outcome, Reconciliation, check_integrity, reconcile
from tests.unit.recon.rows import NO_CHARGE, NOV, ax, ax_file, inv, invoice_file, listing, rules


def run(invoice_lines: list[Any], ax_lines: list[Any]) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*invoice_lines)],
        ax=ax_file(*ax_lines),
        units=listing(),
        rules=rules(),
        period=NOV,
    )


def flags(result: Reconciliation) -> dict[int, str]:
    return {f.source_row: f.kind for f in result.billing_flags}


def test_overdue_when_last_invoice_plus_frequency_is_before_the_period_end() -> None:
    result = run(
        [],
        [
            ax(
                "1", source_row=2, billing_frequency="Μηνιαίο", last_invoice_date=date(2026, 10, 29)
            ),  # due 29/11
            ax(
                "2", source_row=3, billing_frequency="Μηνιαίο", last_invoice_date=date(2026, 10, 30)
            ),  # due 30/11
            ax(
                "3", source_row=4, billing_frequency="Τρίμηνη", last_invoice_date=date(2026, 8, 31)
            ),  # due 30/11
            ax(
                "4", source_row=5, billing_frequency="Τρίμηνη", last_invoice_date=date(2026, 8, 29)
            ),  # due 29/11
            ax(
                "5",
                source_row=6,
                billing_frequency="Εξαμηνιαία",
                last_invoice_date=date(2026, 5, 1),
            ),
            ax("6", source_row=7, billing_frequency="Ετήσια", last_invoice_date=date(2025, 11, 29)),
            ax("7", source_row=8, billing_frequency="Διετία", last_invoice_date=date(2024, 12, 1)),
        ],
    )
    assert flags(result) == {2: "overdue", 5: "overdue", 6: "overdue", 7: "overdue"}


def test_month_end_dates_are_clamped() -> None:
    # 31/8 + 3 months = 30/11 (no 31 November): due on the period end, so not overdue.
    result = run([], [ax("1", billing_frequency="Τρίμηνη", last_invoice_date=date(2026, 8, 31))])
    assert flags(result) == {}


def test_missing_date_and_unknown_frequency_are_flagged_not_guessed() -> None:
    result = run(
        [],
        [
            ax("1", source_row=2, last_invoice_date=None),
            ax("2", source_row=3, billing_frequency="Weekly", last_invoice_date=date(2026, 11, 1)),
        ],
    )
    assert flags(result) == {2: "no_last_invoice_date", 3: "unknown_frequency"}


def test_only_active_charged_lines_are_checked() -> None:
    old = date(2020, 1, 1)
    result = run(
        [],
        [
            ax("1", charge=NO_CHARGE, last_invoice_date=old),
            ax("2", end=date(2026, 10, 31), last_invoice_date=old),
        ],
    )
    assert flags(result) == {}


def test_integrity_passes_on_a_real_run() -> None:
    result = run([inv("1"), inv("2"), inv("3", company="G4S")], [ax("1"), ax("9")])
    report = check_integrity(result)
    assert report.passed, report.failures


def test_a_device_listed_twice_fails_the_no_duplicates_check() -> None:
    result = run([inv("1"), inv("2")], [ax("1")])
    broken = replace(
        result, devices=[*result.devices, replace(result.devices[0], outcome=Outcome.ROUTES)]
    )
    assert "one_outcome_per_device" in check_integrity(broken).failures


def test_a_customer_row_that_lost_a_device_fails_the_roll_up_check() -> None:
    result = run([inv("1"), inv("2")], [ax("1")])
    first = result.customers[0]
    smaller = replace(first, outcomes={**first.outcomes, Outcome.MATCHED_ID: 0})
    broken = replace(result, customers=[smaller, *result.customers[1:]])
    assert "customers_sum_to_devices" in check_integrity(broken).failures


def test_a_3dt_device_with_an_ax_only_outcome_fails_the_3dt_total_check() -> None:
    result = run([inv("1"), inv("2")], [])
    broken = replace(
        result, devices=[replace(result.devices[0], outcome=Outcome.AX_ONLY), *result.devices[1:]]
    )
    assert "3dt_devices_add_up" in check_integrity(broken).failures
