"""Steps 1-3 of plan section 2: the 3DT side, the AX side and the join on the device key."""

from datetime import date
from typing import Any

from app.recon.engine import Outcome, Reconciliation, reconcile
from tests.unit.recon.rows import NO_CHARGE, NOV, ax, ax_file, inv, invoice_file, listing, rules


def outcomes(result: Reconciliation) -> dict[str, Outcome]:
    return {d.device_key: d.outcome for d in result.devices}


def run(invoice_lines: list[Any], ax_lines: list[Any]) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*invoice_lines)],
        ax=ax_file(*ax_lines),
        units=listing(),
        rules=rules(),
        period=NOV,
    )


def test_same_normalised_key_on_both_sides_is_matched_id() -> None:
    result = run([inv(" 3568 12ab ")], [ax("356812AB")])
    assert outcomes(result) == {"356812AB": Outcome.MATCHED_ID}


def test_one_device_per_key_however_many_lines() -> None:
    result = run([inv("1"), inv("1", service_name="Ultimate")], [ax("1"), ax("1", sheet="49")])
    assert len(result.devices) == 1


def test_blank_imeis_are_counted_but_are_not_devices() -> None:
    result = run([inv(None), inv("  "), inv("1")], [])
    assert outcomes(result) == {"1": Outcome.UNEXPLAINED}
    assert result.blank_imei_lines == 2


def test_key_only_in_ax_is_ax_only_and_only_in_3dt_is_unexplained() -> None:
    result = run([inv("1")], [ax("2")])
    assert outcomes(result) == {"1": Outcome.UNEXPLAINED, "2": Outcome.AX_ONLY}


def test_not_charged_lines_are_not_on_the_ax_side() -> None:
    result = run([inv("1")], [ax("1", charge=NO_CHARGE), ax("2", charge=NO_CHARGE)])
    assert outcomes(result) == {"1": Outcome.UNEXPLAINED}


def test_lines_with_suspended_or_postponed_set_still_count() -> None:
    result = run([inv("1")], [ax("1", suspended="1", postponed="1")])
    assert outcomes(result) == {"1": Outcome.MATCHED_ID}


def test_invoiced_device_whose_charged_lines_all_ended_is_ended_line_still_invoiced() -> None:
    lines = [ax("1", end=date(2026, 10, 31)), ax("1", end=date(2025, 1, 31), sheet="49")]
    result = run([inv("1")], lines)
    assert outcomes(result) == {"1": Outcome.ENDED_LINE_STILL_INVOICED}


def test_one_active_line_is_enough_for_matched_id() -> None:
    result = run([inv("1")], [ax("1", end=date(2026, 10, 31)), ax("1", end=date(2026, 11, 1))])
    assert outcomes(result) == {"1": Outcome.MATCHED_ID}


def test_ended_line_not_on_the_invoice_is_not_reported_as_ax_only() -> None:
    result = run([], [ax("1", end=date(2026, 10, 31))])
    assert outcomes(result) == {}


def test_line_not_started_yet_leaves_the_device_unexplained_with_a_reason() -> None:
    result = run([inv("1")], [ax("1", start=date(2026, 12, 1))])
    (device,) = result.devices
    assert device.outcome is Outcome.UNEXPLAINED
    assert device.review_reason == "ax_line_not_started"


def test_disregard_drops_lines_not_devices() -> None:
    result = run(
        [inv("1", company="G4S"), inv("2", company=" g4s demo company "), inv("2", company="ACME")],
        [],
    )
    assert outcomes(result) == {"2": Outcome.UNEXPLAINED}
    assert result.devices[0].td_company == "ACME"
    assert result.disregarded_devices == 1


def test_company_is_from_the_last_line_and_unit_name_from_the_first() -> None:
    result = run(
        [inv("1", company="OLD", unit="AAA-1111"), inv("1", company="NEW", unit="BBB-2222")], []
    )
    (device,) = result.devices
    assert (device.td_company, device.td_unit_name) == ("NEW", "AAA-1111")


def test_ax_details_come_from_the_first_active_charged_line() -> None:
    lines = [
        ax("1", customer="OLD", end=date(2026, 10, 31)),
        ax("1", customer="C1", vehicle="ΙΚΑ-1234"),
        ax("1", customer="C2", sheet="49", product="X"),
    ]
    (device,) = run([inv("1")], lines).devices
    assert device.ax_billing_customer_code == "C1"
    assert device.ax_vehicle == "ΙΚΑ-1234"
    assert device.ax_entities == ("41", "49")
