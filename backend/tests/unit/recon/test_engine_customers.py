"""Step 8: roll-up to customer, and the Greece / International tag per invoice."""

from typing import Any

from app.imports.invoice import InvoiceFile
from app.recon.engine import Outcome, Reconciliation, reconcile
from tests.unit.recon.rows import NOV, ax, ax_file, inv, invoice_file, listing, rules, unit


def run(invoices: list[InvoiceFile], ax_lines: list[Any], units: list[Any] = ()) -> Reconciliation:  # type: ignore[assignment]
    return reconcile(
        invoices=invoices, ax=ax_file(*ax_lines), units=listing(*units), rules=rules(), period=NOV
    )


def customer_of(result: Reconciliation) -> dict[str, tuple[str, bool]]:
    return {d.device_key: (d.customer_id, d.customer_from_ax) for d in result.devices}


def test_ax_devices_take_the_billing_code_of_their_first_active_charged_line() -> None:
    result = run(
        [invoice_file(inv("1"))],
        [ax("1", customer="C2"), ax("1", customer="C1", sheet="49"), ax("2", customer="C3")],
    )
    assert customer_of(result) == {"1": ("C2", True), "2": ("C3", True)}


def test_3dt_devices_without_ax_take_the_customer_their_company_is_most_often_matched_to() -> None:
    result = run(
        [
            invoice_file(
                inv("1", company="ACME"),
                inv("2", company="ACME"),
                inv("3", company="ACME"),
                inv("4", company="ACME"),
                inv("5", company="LONE"),
            )
        ],
        [ax("1", customer="C1"), ax("2", customer="C2"), ax("3", customer="C2")],
    )
    assert customer_of(result)["4"] == ("C2", True)
    assert customer_of(result)["5"] == ("LONE", False)


def test_ties_between_customers_go_to_the_lowest_code() -> None:
    result = run(
        [invoice_file(inv("1"), inv("2"), inv("3"))],
        [ax("1", customer="C9"), ax("2", customer="C1")],
    )
    assert customer_of(result)["3"] == ("C1", True)


def test_customer_rows_count_each_outcome_and_the_gap() -> None:
    result = run(
        [invoice_file(inv("1"), inv("2"), inv("3", company="LONE"))],
        [ax("1", customer="C1"), ax("9", customer="C1"), ax("8", customer="C1")],
    )
    rows = {c.customer_id: c for c in result.customers}
    c1 = rows["C1"]
    assert (c1.td_devices, c1.ax_devices) == (2, 3)
    assert c1.outcomes == {Outcome.MATCHED_ID: 1, Outcome.UNEXPLAINED: 1, Outcome.AX_ONLY: 2}
    assert c1.gap == -1
    assert c1.flag == "ax_bills_more"
    assert rows["LONE"].flag == "3dt_bills_more"


def test_flags() -> None:
    result = run(
        [invoice_file(inv("1"), inv("2"))],
        [ax("1", customer="C1"), ax("2", customer="C2"), ax("3", customer="C2")],
    )
    flags = {c.customer_id: c.flag for c in result.customers}
    assert flags == {"C1": "ok", "C2": "ax_bills_more"}
    result = run(
        [invoice_file(inv("1"), inv("2"))], [ax("1", customer="C1"), ax("3", customer="C1")]
    )
    assert {c.customer_id: c.flag for c in result.customers} == {"C1": "same_count_different_units"}


def test_region_greece_when_most_of_an_invoices_imeis_are_in_the_listing() -> None:
    greek = invoice_file(inv("1"), inv("2"), inv("3"))
    intl = invoice_file(inv("7"), inv("8"), inv("1"))
    result = run([greek, intl], [], [unit("1"), unit("2")])
    regions = {d.device_key: d.td_region for d in result.devices}
    assert regions == {
        "1": "greece",
        "2": "greece",
        "3": "greece",
        "7": "international",
        "8": "international",
    }


def test_a_confirmed_mapping_wins_over_the_most_often_matched_customer() -> None:
    invoices = [
        invoice_file(
            inv("1", company="ACME"),
            inv("2", company="ACME"),
            inv("3", company="Lone  Co"),
        )
    ]
    ax_lines = [ax("1", customer="C1")]
    plain = run(invoices, ax_lines)
    mapped = reconcile(
        invoices=invoices,
        ax=ax_file(*ax_lines),
        units=listing(),
        rules=rules(),
        period=NOV,
        customer_map={"ACME": "C7", "LONE CO": "C5"},
    )
    # Device 1 keeps its own AX line's code; the others take the mapped code, whose key is
    # the company trimmed, upper-cased and with runs of spaces made one.
    assert customer_of(mapped) == {"1": ("C1", True), "2": ("C7", True), "3": ("C5", True)}
    assert customer_of(plain)["2"] == ("C1", True)
    assert {d.device_key: d.outcome for d in mapped.devices} == {
        d.device_key: d.outcome for d in plain.devices
    }
