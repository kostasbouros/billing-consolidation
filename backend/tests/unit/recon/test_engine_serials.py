"""Rules that test a device's serial number (ADR 0019). Expected values by hand."""

from datetime import date

import pytest

from app.recon.engine import ActiveFinding, Outcome, Reconciliation, reconcile
from app.recon.rules import (
    MAX_SERIALS,
    Category,
    Condition,
    FieldName,
    Op,
    OwnCategory,
    OwnRule,
    Pattern,
    RuleSet,
)
from tests.unit.recon.rows import NO_CHARGE, NOV, ax, ax_file, inv, invoice_file, listing, unit

ENDED = date(2026, 1, 31)


def serial(field: FieldName, op: Op, value: str) -> Condition:
    return Condition(field, op, value)


def own(*conditions: Condition) -> RuleSet:
    rule = OwnRule.of(conditions, applies_to="all")
    return RuleSet(frozenset(), own=(OwnCategory("S", (rule,)),))


def run(rule_set: RuleSet) -> Reconciliation:
    """861 is on both sides, 862 in 3DT only, 863 in AX only, 864 in 3DT with an ended AX line,
    865 in 3DT with an AX line that is not charged, 866 an Active unit on neither side."""
    return reconcile(
        invoices=[invoice_file(inv("861"), inv("862"), inv("864"), inv("865"))],
        ax=ax_file(ax("861"), ax("863"), ax("864", end=ENDED), ax("865", charge=NO_CHARGE)),
        units=listing(unit("866")),
        rules=rule_set,
        period=NOV,
    )


def reached(rule_set: RuleSet) -> set[str]:
    result = run(rule_set)
    devices = {d.device_key for d in result.devices if d.category == "S"}
    return devices | {a.device_key for a in result.active_units if a.category == "S"}


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("serial", {"861", "862", "863", "864", "865", "866"}),
        ("3dt_serial", {"861", "862", "864", "865"}),
        ("ax_serial", {"861", "863"}),
    ],
)
def test_each_field_reaches_the_devices_of_its_side(field: FieldName, expected: set[str]) -> None:
    assert reached(own(serial(field, "starts_with", "86"))) == expected


def test_a_3dt_and_an_ax_condition_together_reach_the_devices_on_both_sides() -> None:
    both = own(serial("3dt_serial", "starts_with", "86"), serial("ax_serial", "starts_with", "86"))
    assert reached(both) == {"861"}


def test_a_match_stays_and_a_device_without_one_is_explained() -> None:
    result = run(own(serial("serial", "starts_with", "86")))
    assert {d.device_key: d.outcome for d in result.devices} == {
        "861": Outcome.MATCHED_ID,
        "862": Outcome.OWN_CATEGORY,
        "863": Outcome.OWN_CATEGORY,
        "864": Outcome.ENDED_LINE_STILL_INVOICED,
        "865": Outcome.OWN_CATEGORY,
    }
    assert [a.finding for a in result.active_units] == [ActiveFinding.OWN_CATEGORY]


def test_a_built_in_category_can_test_the_serial() -> None:
    pattern = Pattern.of(Category.ONCE, [serial("3dt_serial", "is", "862")])
    result = run(RuleSet(frozenset(), {Category.ONCE: (pattern,)}))
    assert [d.device_key for d in result.devices if d.outcome is Outcome.ONCE] == ["862"]


def matches(op: Op, value: str, key: str) -> bool:
    return OwnRule.of([serial("serial", op, value)], applies_to="all").matches({"serial": (key,)})


@pytest.mark.parametrize(
    ("op", "value", "key", "expected"),
    [
        ("is", " 860 123 ", "860123", True),
        ("is", "860e12ab", "860E12AB", True),
        ("is", "860123", "0860123", False),  # a leading zero is part of the serial
        ("contains", "0 12", "860123", True),
        ("starts_with", "8601", "860123", True),
        ("starts_with", "601", "860123", False),
        ("one_of", "111\n860 123\r\n222", "860123", True),
        ("one_of", "111, 860123;222", "860123", True),
        ("one_of", "111\t860123", "860123", True),
        ("one_of", "111\n\n,860123,\n", "860123", True),
        ("one_of", "8601\n0123", "860123", False),  # whole serials only
        ("one_of", "111 860123", "860123", False),  # a space does not separate
    ],
)
def test_how_a_serial_is_compared(op: Op, value: str, key: str, expected: bool) -> None:
    assert matches(op, value, key) is expected


@pytest.mark.parametrize("op", ["is", "contains", "starts_with", "one_of"])
def test_a_serial_without_a_value_is_refused(op: Op) -> None:
    with pytest.raises(ValueError, match="empty value"):
        matches(op, " \n ", "1")


def test_a_list_of_separators_only_is_refused() -> None:
    with pytest.raises(ValueError, match="empty value"):
        matches("one_of", " ,;\n", "1")


@pytest.mark.parametrize(
    ("op", "value"),
    [
        ("is", "3.56938E+14"),
        ("one_of", "111\n3.56938E+14"),
        ("one_of", "111\n3,56938E+14\n222"),  # Greek Excel writes a decimal comma
    ],
)
def test_a_serial_excel_shortened_is_refused_without_repeating_it(op: Op, value: str) -> None:
    with pytest.raises(ValueError, match="shortened by Excel") as refused:
        matches(op, value, "1")
    assert "56938" not in str(refused.value)


def test_a_list_holds_1000_different_serials_at_most() -> None:
    assert MAX_SERIALS == 1000
    full = [str(n) for n in range(1000)]
    assert matches("one_of", "\n".join([*full, "0"]), "999")  # one of them twice
    with pytest.raises(ValueError, match="more than 1000"):
        matches("one_of", "\n".join([*full, "1000"]), "999")


def test_a_list_is_for_serial_numbers_only() -> None:
    with pytest.raises(ValueError, match="serial number"):
        OwnRule.of([Condition("customer", "one_of", "ACME")], applies_to="all")
