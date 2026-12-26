"""Rules that test the region of a device's distributor (ADR 0018). Expected values by hand."""

from typing import Any

import pytest

from app.recon.distributors import device_distributors
from app.recon.engine import ActiveFinding, Outcome, Reconciliation, reconcile
from app.recon.rules import AppliesTo, Condition, OwnCategory, OwnRule, RuleSet
from tests.unit.recon.rows import NOV, ax, ax_file, inv, invoice_file, listing, rules, unit

INVOICED = [inv("1"), inv("2")]  # 1 is matched, 2 is on the invoice only
BILLED = [ax("1"), ax("3")]  # 3 is in AX only


def in_cyprus(applies_to: AppliesTo = "td_only", value: str = "Cyprus") -> RuleSet:
    rule = OwnRule.of([Condition("distributor_region", "is", value)], applies_to=applies_to)
    return RuleSet(frozenset(), own=(OwnCategory("CY", (rule,)),))


def run(rule_set: RuleSet, regions: dict[str, str] | None, units: Any = ()) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*INVOICED)],
        ax=ax_file(*BILLED),
        units=listing(*units),
        rules=rule_set,
        period=NOV,
        regions=regions,
    )


def by_key(result: Reconciliation) -> dict[str, tuple[Outcome, str | None]]:
    return {d.device_key: (d.outcome, d.category) for d in result.devices}


def test_an_unexplained_device_of_the_region_gets_the_category() -> None:
    regions = {"1": "Cyprus", "2": "Cyprus", "3": "Cyprus"}
    assert by_key(run(in_cyprus(), regions)) == {
        "1": (Outcome.MATCHED_ID, None),
        "2": (Outcome.OWN_CATEGORY, "CY"),
        "3": (Outcome.AX_ONLY, None),
    }


@pytest.mark.parametrize("regions", [None, {}, {"1": "Cyprus"}, {"2": "Greece"}])
def test_a_device_of_another_region_or_of_none_stays_unexplained(
    regions: dict[str, str] | None,
) -> None:
    assert by_key(run(in_cyprus(), regions))["2"] == (Outcome.UNEXPLAINED, None)


def test_capitals_accents_and_spaces_of_a_region_do_not_matter() -> None:
    found = by_key(run(in_cyprus(value="ΚΥΠΡΟΣ"), {"2": " Κύπρος "}))
    assert found["2"] == (Outcome.OWN_CATEGORY, "CY")


def test_an_active_unit_on_neither_side_is_tested_on_its_region_too() -> None:
    (found,) = run(in_cyprus("no_match"), {"9": "Cyprus"}, [unit("9")]).active_units
    assert (found.finding, found.category) == (ActiveFinding.OWN_CATEGORY, "CY")


def test_a_rule_set_knows_whether_a_rule_tests_a_field() -> None:
    assert in_cyprus().uses("distributor_region")
    assert not in_cyprus().uses("customer")
    built_in = rules(once="ACME")
    assert built_in.uses("3dt_company")
    assert not built_in.uses("distributor_region")


def test_the_distributors_are_the_same_before_and_after_the_regions() -> None:
    """A run works them out from a first result, then reconciles again with their regions."""
    files = [(invoice_file(*INVOICED), 7)]
    units = [unit("9")]
    first, second = (
        run(in_cyprus("all"), None, units),
        run(in_cyprus("all"), {"2": "Cyprus"}, units),
    )
    assert by_key(first) != by_key(second)
    expected = {"1": 7, "2": 7, "3": 7, "9": 7}  # 3 by its customer, 9 by its company
    for result in (first, second):
        assert device_distributors(result, files, listing(*units), {}) == expected
