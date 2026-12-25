"""Steps 6 and 7: the unexplained split with unit status, and the active-units check."""

from datetime import date
from typing import Any

import pytest

from app.recon.engine import ActiveFinding, Outcome, Reconciliation, check_integrity, reconcile
from app.recon.rules import RuleSet
from tests.unit.recon.rows import (
    NO_CHARGE,
    NOV,
    ax,
    ax_file,
    inv,
    invoice_file,
    listing,
    rules,
    unit,
)


def run(
    invoice_lines: list[Any], ax_lines: list[Any], units: list[Any], rule_set: RuleSet | None = None
) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*invoice_lines)],
        ax=ax_file(*ax_lines),
        units=listing(*units),
        rules=rule_set or rules(),
        period=NOV,
    )


def test_unit_details_come_from_the_first_listing_row() -> None:
    result = run([inv("1")], [], [unit("1", "Inactive"), unit(" 1 ", "Active")])
    (device,) = result.devices
    assert device.unit_status == "Inactive"


def test_unexplained_group_says_whether_the_company_is_in_ax() -> None:
    result = run(
        [
            inv("1", company="IN AX"),
            inv("2", company="IN AX"),
            inv("3", company="ONLY 3DT"),
            inv("4", company="BY VEHICLE", unit="IKA-1234"),
            inv("5", company="BY VEHICLE"),
        ],
        [ax("1"), ax(None, vehicle="IKA-1234")],
        [unit("2", "Active")],
    )
    groups = {d.device_key: (d.unexplained_group, d.unit_status) for d in result.devices}
    assert groups["2"] == ("company_in_ax", "Active")
    assert groups["3"] == ("company_not_in_ax", None)
    assert groups["5"] == ("company_in_ax", None)  # its company has a matched_vehicle device
    assert groups["1"] == (None, None)  # matched: no group


def finding(result: Reconciliation) -> dict[str, ActiveFinding]:
    return {u.device_key: u.finding for u in result.active_units}


def test_only_active_units_on_no_invoice_and_not_on_the_ax_side_are_checked() -> None:
    result = run(
        [inv("1"), inv("2", company="G4S")],
        [ax("3"), ax("4", end=date(2026, 10, 31))],
        [unit("1"), unit("2"), unit("3"), unit("4"), unit("5", "Inactive"), unit(None)],
    )
    # "2" is on the invoice under a disregarded company: still on an invoice line.
    assert set(finding(result)) == {"4"}


def test_each_active_unit_finding() -> None:
    result = run(
        [],
        [
            ax("9", vehicle="IKA-1111"),
            ax(None, vehicle="IKA-2222"),
            ax("13", charge=NO_CHARGE),
            ax("14", end=date(2026, 10, 31)),
        ],
        [
            unit("10", company="G4S"),
            unit("11", company="XPO GROUP"),
            unit("12", name="IKA-1111 (van)"),
            unit("15", name="ika 2222"),
            unit("13"),
            unit("14"),
            unit("16"),
        ],
        rules(routes="^XPO"),
    )
    assert finding(result) == {
        "10": ActiveFinding.G4S_INTERNAL,
        "11": ActiveFinding.ROUTES,
        "12": ActiveFinding.VEHICLE_BILLED_OTHER_SERIAL,
        "15": ActiveFinding.VEHICLE_BILLED_NO_SERIAL,
        "13": ActiveFinding.AX_LINE_NOT_CHARGED,
        "14": ActiveFinding.AX_LINE_NOT_CHARGED,
        "16": ActiveFinding.NOT_INVOICED_ANYWHERE,
    }


def test_g4s_internal_wins_over_a_rule_and_rules_go_in_plan_order() -> None:
    result = run(
        [],
        [],
        [unit("1", company="G4S"), unit("2", company="ACME")],
        rules(routes="ACME", template="ACME"),
    )
    assert finding(result) == {"1": ActiveFinding.G4S_INTERNAL, "2": ActiveFinding.ROUTES}


def test_an_active_unit_with_no_ax_line_stays_unexplained() -> None:
    result = run([inv("1")], [], [unit("1")])
    assert result.devices[0].outcome is Outcome.UNEXPLAINED


def test_an_inactive_unit_that_ax_does_not_bill_has_its_own_outcome() -> None:
    result = run([inv("1")], [], [unit("1", " Inactive ")])
    (device,) = result.devices
    assert device.outcome is Outcome.INACTIVE_NOT_BILLED
    assert device.on_invoice
    assert device.unexplained_group is None


def test_a_unit_that_is_not_in_the_listing_stays_unexplained() -> None:
    assert run([inv("1")], [], []).devices[0].outcome is Outcome.UNEXPLAINED


@pytest.mark.parametrize(
    ("line", "ax_line", "outcome"),
    [
        (inv("1"), ax("1"), Outcome.MATCHED_ID),
        (inv("1"), ax("1", end=date(2026, 10, 31)), Outcome.ENDED_LINE_STILL_INVOICED),
        (inv("1"), ax("1", start=date(2026, 12, 1)), Outcome.UNEXPLAINED),
        (inv("1", unit="IKA-1234"), ax(None, vehicle="IKA-1234"), Outcome.MATCHED_VEHICLE),
        (inv("1", company="XPO"), ax("9"), Outcome.ROUTES),
    ],
)
def test_an_inactive_unit_that_something_else_explains_keeps_that_outcome(
    line: Any, ax_line: Any, outcome: Outcome
) -> None:
    result = run([line], [ax_line], [unit("1", "Inactive")], rules(routes="^XPO"))
    assert {d.device_key: d.outcome for d in result.devices}["1"] is outcome


def test_an_inactive_unbilled_unit_is_left_out_of_the_customer_rows_and_integrity_passes() -> None:
    result = run(
        [inv("1", company="BOTH"), inv("2", company="BOTH"), inv("3", company="ONLY INACTIVE")],
        [],
        [unit("1", "Inactive"), unit("2"), unit("3", "Inactive")],
    )
    (row,) = result.customers
    assert (row.customer_id, row.td_devices, row.gap) == ("BOTH", 1, 1)
    assert row.outcomes == {Outcome.UNEXPLAINED: 1}
    report = check_integrity(result)
    assert report.passed, report.failures


def test_an_inactive_unbilled_unit_is_not_flagged_as_a_probable_swap() -> None:
    # The plates agree but the vehicle keys do not, so this is a swap and not a vehicle match.
    result = run(
        [inv("1", unit="IKA-1234 VAN")],
        [ax("2", vehicle="IKA-1234")],
        [unit("1", "Inactive")],
    )
    swaps = {d.device_key: d.probable_swap for d in result.devices}
    assert swaps == {"1": False, "2": True}


@pytest.mark.parametrize("status", ["Active", "Inactive"])
def test_a_device_only_on_lines_ax_does_not_charge_says_so(status: str) -> None:
    result = run([inv("1"), inv("2")], [ax("1", charge=NO_CHARGE)], [unit("1", status)])
    reasons = {d.device_key: d.review_reason for d in result.devices}
    assert reasons == {"1": "ax_line_not_charged", "2": None}
