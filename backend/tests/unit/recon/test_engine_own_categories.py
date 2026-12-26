"""Own categories (ADR 0016): put beside the match result, after every other step. Match % and the
3DT devices never change because of one."""

from datetime import date
from typing import Any

import pytest

from app.recon.engine import ActiveFinding, Outcome, Reconciliation, check_integrity, reconcile
from app.recon.kpis import kpis
from app.recon.period import Period
from app.recon.rules import (
    AppliesTo,
    Category,
    Condition,
    OwnCategory,
    OwnRule,
    Pattern,
    RuleSet,
)
from tests.unit.recon.rows import NOV, ax, ax_file, inv, invoice_file, listing, unit

C1 = Condition("customer", "is", "Customer C1")
ACME = Condition("3dt_company", "is", "ACME")
NARROW: tuple[AppliesTo, ...] = ("no_match", "td_only")


def own(key: str, condition: Condition, applies_to: AppliesTo = "all") -> OwnCategory:
    return OwnCategory(key, (OwnRule.of([condition], applies_to=applies_to),))


def rule_set(*categories: OwnCategory, **patterns: str) -> RuleSet:
    built_in = {Category(k): (Pattern.compile(v, Category(k)),) for k, v in patterns.items()}
    return RuleSet(frozenset(), built_in, own=categories)


def run(
    invoice_lines: list[Any], ax_lines: list[Any], rules: RuleSet, units: list[Any] | None = None
) -> Reconciliation:
    return reconcile(
        invoices=[invoice_file(*invoice_lines)],
        ax=ax_file(*ax_lines),
        units=listing(*units or []),
        rules=rules,
        period=NOV,
    )


def by_key(result: Reconciliation) -> dict[str, tuple[Outcome, str | None]]:
    return {d.device_key: (d.outcome, d.category) for d in result.devices}


# One customer with a matched device (1), one on the invoice only (2) and one in AX only (3).
INVOICED = [inv("1"), inv("2")]
BILLED = [ax("1"), ax("3")]


def test_a_whole_customer_keeps_its_matches_and_explains_the_rest() -> None:
    assert by_key(run(INVOICED, BILLED, rule_set(own("K", C1)))) == {
        "1": (Outcome.MATCHED_ID, "K"),
        "2": (Outcome.OWN_CATEGORY, "K"),
        "3": (Outcome.OWN_CATEGORY, "K"),
    }


def test_only_devices_without_a_match_leaves_matched_ones_alone() -> None:
    assert by_key(run(INVOICED, BILLED, rule_set(own("K", C1, "no_match")))) == {
        "1": (Outcome.MATCHED_ID, None),
        "2": (Outcome.OWN_CATEGORY, "K"),
        "3": (Outcome.OWN_CATEGORY, "K"),
    }


@pytest.mark.parametrize(
    ("line", "ax_lines", "units", "patterns", "expected"),
    [
        (inv("1", unit="IKA-1234"), [ax(None, vehicle="IKA-1234")], [], {}, "matched_vehicle"),
        (inv("1"), [], [], {"standby": "ACME"}, "standby"),
        (inv("1"), [ax("1", end=date(2026, 9, 30))], [], {}, "ended_line_still_invoiced"),
        (inv("1"), [], [unit("1", "Inactive")], {}, "inactive_not_billed"),
    ],
)
def test_other_results_keep_their_outcome_and_get_the_category(
    line: Any, ax_lines: list[Any], units: list[Any], patterns: dict[str, str], expected: str
) -> None:
    result = run([line], ax_lines, rule_set(own("K", ACME), **patterns), units)
    assert by_key(result)["1"] == (Outcome(expected), "K")
    for narrow_to in NARROW:
        narrow = run([line], ax_lines, rule_set(own("K", ACME, narrow_to), **patterns), units)
        assert by_key(narrow)["1"] == (Outcome(expected), None)


def test_the_first_category_in_the_list_wins() -> None:
    first, second = own("FIRST", ACME), own("SECOND", ACME)
    assert by_key(run([inv("1")], [], rule_set(first, second)))["1"][1] == "FIRST"
    assert by_key(run([inv("1")], [], rule_set(second, first)))["1"][1] == "SECOND"


def test_a_narrower_category_does_not_hide_a_later_one_from_matched_devices() -> None:
    rules = rule_set(own("REST", C1, "no_match"), own("ALL", C1))
    assert {k: c for k, (_, c) in by_key(run(INVOICED, BILLED, rules)).items()} == {
        "1": "ALL",
        "2": "REST",
        "3": "REST",
    }


def test_an_own_rule_applies_only_within_its_months() -> None:
    late = OwnRule.of([ACME], applies_to="all", valid_from=Period.parse("2026-12"))
    result = run([inv("1")], [], rule_set(OwnCategory("K", (late,))))
    assert by_key(result)["1"] == (Outcome.UNEXPLAINED, None)


def test_match_pct_and_3dt_devices_do_not_change() -> None:
    lines, billed = [*INVOICED, inv("4", company="OTHER")], [*BILLED, ax("5", customer="C5")]
    units = [unit("2", "Inactive")]
    before = kpis(run(lines, billed, rule_set(), units), billed, 90)
    after = kpis(run(lines, billed, rule_set(own("K", C1)), units), billed, 90)
    for name in ("td_units", "matched", "name_matched", "match_pct", "ax_units"):
        assert after[name] == before[name], name
    assert (before["td_only"], before["ax_only"], before["own_category"]) == (1, 2, 0)
    assert (after["td_only"], after["ax_only"], after["own_category"]) == (1, 1, 1)


def test_the_gap_closes_and_integrity_passes() -> None:
    result = run([*INVOICED, inv("6")], BILLED, rule_set(own("K", C1)))
    (row,) = result.customers
    assert (row.gap, row.flag) == (0, "own_category")
    assert row.outcomes == {Outcome.MATCHED_ID: 1, Outcome.OWN_CATEGORY: 3}
    assert check_integrity(result).passed


def test_a_moved_device_opens_no_swap() -> None:
    lines, billed = [inv("1", unit="IKA-1234 van")], [ax("2", vehicle="old IKA-1234")]
    assert all(d.probable_swap for d in run(lines, billed, rule_set()).devices)
    moved = run(lines, billed, rule_set(own("K", ACME)))
    assert {d.device_key: d.probable_swap for d in moved.devices} == {"1": False, "2": True}


def test_an_active_unit_nobody_bills_is_listed_under_its_category() -> None:
    (found,) = run([], [], rule_set(own("K", ACME)), [unit("9")]).active_units
    assert (found.finding, found.category) == (ActiveFinding.OWN_CATEGORY, "K")
    (built_in,) = run([], [], rule_set(own("K", ACME), once="ACME"), [unit("9")]).active_units
    assert (built_in.finding, built_in.category) == (ActiveFinding.ONCE, None)


def test_a_pattern_never_reaches_a_device_without_a_company() -> None:
    """Review Focus 2: "everything not ACME" must not take every AX only device with it."""
    lines, billed = [inv("1"), inv("2", company="OTHER"), inv("4", company="")], [ax("3")]
    for pattern in ("^(?!ACME)", "^$|OTHER"):
        rules = rule_set(own("K", Condition("3dt_company", "pattern", pattern)))
        assert by_key(run(lines, billed, rules)) == {
            "1": (Outcome.UNEXPLAINED, None),
            "2": (Outcome.OWN_CATEGORY, "K"),
            "3": (Outcome.AX_ONLY, None),
            "4": (Outcome.UNEXPLAINED, None),
        }, pattern


def test_only_3dt_devices_without_a_match_leaves_ax_only_ones_alone() -> None:
    assert by_key(run(INVOICED, BILLED, rule_set(own("K", C1, "td_only")))) == {
        "1": (Outcome.MATCHED_ID, None),
        "2": (Outcome.OWN_CATEGORY, "K"),
        "3": (Outcome.AX_ONLY, None),
    }


def test_only_3dt_devices_without_a_match_leaves_active_units_on_no_invoice_alone() -> None:
    (found,) = run([], [], rule_set(own("K", ACME, "td_only")), [unit("9")]).active_units
    assert (found.finding, found.category) == (ActiveFinding.NOT_INVOICED_ANYWHERE, None)
