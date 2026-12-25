"""Steps 4 and 5: classification rules, then the second review by vehicle."""

from dataclasses import replace
from typing import Any

import pytest

from app.recon.engine import Outcome, Reconciliation, reconcile
from app.recon.rules import Category, Condition, FieldName, Pattern, RuleSet
from tests.unit.recon.rows import NOV, ax, ax_file, inv, invoice_file, listing, rules, unit


def run(
    invoice_lines: list[Any],
    ax_lines: list[Any],
    rule_set: RuleSet | None = None,
    units: list[Any] | None = None,
) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*invoice_lines)],
        ax=ax_file(*ax_lines),
        units=listing(*units or []),
        rules=rule_set or rules(),
        period=NOV,
    )


def by_key(result: Reconciliation) -> dict[str, tuple[Outcome, str | None]]:
    return {d.device_key: (d.outcome, d.review_reason) for d in result.devices}


def test_each_rule_category_names_the_outcome() -> None:
    rs = rules(routes="^XPO", template="template", standby="^WUC#", once="DEDDIE")
    result = run(
        [
            inv("1", company="XPO LOGISTICS"),
            inv("2", company="Demo TEMPLATE"),
            inv("3", company="wuc#7"),
            inv("4", company="DEDDIE"),
            inv("5", company="ACME"),
        ],
        [],
        rs,
    )
    assert {k: o for k, (o, _) in by_key(result).items()} == {
        "1": Outcome.ROUTES,
        "2": Outcome.TEMPLATE,
        "3": Outcome.STANDBY,
        "4": Outcome.ONCE,
        "5": Outcome.UNEXPLAINED,
    }


def test_rules_never_touch_matched_or_ended_devices() -> None:
    rs = rules(routes="ACME")
    result = run(
        [inv("1"), inv("2")], [ax("1"), ax("2", end=NOV.start.replace(day=1).replace(month=10))], rs
    )
    assert {k: o for k, (o, _) in by_key(result).items()} == {
        "1": Outcome.MATCHED_ID,
        "2": Outcome.ENDED_LINE_STILL_INVOICED,
    }


def test_rules_win_over_a_vehicle_match() -> None:
    result = run(
        [inv("1", company="XPO", unit="ΙΚΑ-1234")],
        [ax("2", vehicle="IKA1234")],
        rules(routes="XPO"),
    )
    assert by_key(result)["1"] == (Outcome.ROUTES, None)
    # monthly_recon.py line 112: still ax_only, with the vehicle noted for review.
    assert by_key(result)["2"] == (Outcome.AX_ONLY, "vehicle_on_other_3dt_device")


def test_vehicle_on_an_ax_only_serial_is_a_swap_and_both_sides_match() -> None:
    result = run([inv("1", unit="ika 1234")], [ax("2", vehicle="ΙΚΑ-1234")])
    assert by_key(result) == {
        "1": (Outcome.MATCHED_VEHICLE, "vehicle_on_ax_only_serial"),
        "2": (Outcome.MATCHED_VEHICLE, "vehicle_on_3dt_only_device"),
    }


def test_vehicle_billed_on_another_matched_serial() -> None:
    result = run([inv("1", unit="IKA-1234"), inv("3")], [ax("3", vehicle="IKA 1234")])
    assert by_key(result)["1"] == (Outcome.MATCHED_VEHICLE, "vehicle_on_other_serial")
    assert by_key(result)["3"] == (Outcome.MATCHED_ID, None)


def test_vehicle_billed_on_a_charged_line_without_serial() -> None:
    result = run([inv("1", unit="IKA-1234")], [ax(None, vehicle="IKA-1234")])
    assert by_key(result) == {"1": (Outcome.MATCHED_VEHICLE, "vehicle_on_line_without_serial")}


def test_the_name_without_bracketed_text_is_tried_too() -> None:
    result = run([inv("1", unit="IKA-1234 (truck 7)")], [ax(None, vehicle="IKA1234")])
    assert by_key(result)["1"][0] is Outcome.MATCHED_VEHICLE


def test_inactive_or_uncharged_lines_give_no_vehicle_match() -> None:
    result = run(
        [inv("1", unit="IKA-1234"), inv("2", unit="ABC-5678")],
        [
            ax(None, vehicle="IKA-1234", end=NOV.start.replace(month=10)),
            ax(None, vehicle="ABC-5678", charge="ΜΗ_ΧΡΕΩΣΗ"),
        ],
    )
    assert {k: o for k, (o, _) in by_key(result).items()} == {
        "1": Outcome.UNEXPLAINED,
        "2": Outcome.UNEXPLAINED,
    }


def test_ax_only_matches_only_a_3dt_only_vehicle_not_a_matched_one() -> None:
    # "3" is matched by id and has the vehicle on the 3DT side; ax-only "2" has it too.
    result = run([inv("3", unit="IKA-1234")], [ax("3"), ax("2", vehicle="IKA-1234")])
    assert by_key(result)["2"] == (Outcome.AX_ONLY, "vehicle_on_other_3dt_device")


def test_short_vehicle_names_never_match() -> None:
    result = run([inv("1", unit="AB-12")], [ax("2", vehicle="AB-12")])
    assert {k: o for k, (o, _) in by_key(result).items()} == {
        "1": Outcome.UNEXPLAINED,
        "2": Outcome.AX_ONLY,
    }


def test_probable_swap_flags_both_devices_by_plate() -> None:
    result = run([inv("1", unit="Truck ΙΚΑ-1234 north")], [ax("2", vehicle="ika 1234")])
    assert {d.device_key: d.probable_swap for d in result.devices} == {"1": True, "2": True}


def once(name: FieldName, value: str) -> RuleSet:
    rule = Pattern.of(Category.ONCE, [Condition(name, "is", value)])
    return RuleSet(frozenset(), {Category.ONCE: (rule,)})


def test_a_rule_can_test_the_customer_a_company_belongs_to() -> None:
    # Device 1 is matched, so ACME belongs to customer C1, and device 2 with it.
    result = run([inv("1"), inv("2")], [ax("1")], once("customer", "Customer C1"))
    assert {k: o for k, (o, _) in by_key(result).items()} == {
        "1": Outcome.MATCHED_ID,
        "2": Outcome.ONCE,
    }


def test_a_company_without_an_ax_customer_is_its_own_customer() -> None:
    result = run([inv("1", company="NEW CO")], [], once("customer", "New Co"))
    assert by_key(result)["1"][0] is Outcome.ONCE


def test_a_rule_can_test_a_3dt_service() -> None:
    result = run([inv("1", service_name="Basic"), inv("1")], [], once("service", "google"))
    assert by_key(result)["1"][0] is Outcome.ONCE


@pytest.mark.parametrize(
    ("name", "column"),
    [
        ("product", "product_info"),
        ("unit_group", "unit_group"),
        ("tags", "tags"),
        ("unit_status", "status"),
    ],
)
def test_a_rule_can_test_a_field_of_the_unit_listing(name: FieldName, column: str) -> None:
    given: dict[str, Any] = {column: "X1"}
    row = replace(unit("1"), **given)
    assert by_key(run([inv("1")], [], once(name, "X1"), [row]))["1"][0] is Outcome.ONCE
    assert by_key(run([inv("1")], [], once(name, "X2"), [row]))["1"][0] is Outcome.UNEXPLAINED


def test_an_active_unit_on_no_invoice_is_tested_on_the_same_fields() -> None:
    row = replace(unit("9"), product_info="X1")
    (found,) = run([], [], once("product", "X1"), [row]).active_units
    assert found.finding == "once"


def test_the_customer_of_an_active_unit_follows_its_company() -> None:
    result = run([inv("1")], [ax("1")], once("customer", "Customer C1"), [unit("9")])
    (found,) = result.active_units
    assert found.finding == "once"


def test_a_customer_with_two_names_has_the_last_in_sort_order_as_on_customers() -> None:
    lines = [
        replace(ax("1"), billing_customer_name="B LTD"),
        replace(ax("3"), billing_customer_name="A LTD"),
    ]
    result = run([inv("1"), inv("2"), inv("3")], lines, once("customer", "B Ltd"))
    assert by_key(result)["2"][0] is Outcome.ONCE
