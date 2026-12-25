from pathlib import Path

import pytest

from app.recon.period import Period
from app.recon.rules import (
    DEFAULT_RULES_DIR,
    Category,
    Condition,
    Op,
    Pattern,
    RuleEntry,
    RuleSet,
    build_rule_set,
    company_facts,
    load_rule_files,
)

RULES_DIR = DEFAULT_RULES_DIR
NOV = Period.parse("2026-11")


@pytest.fixture(scope="module")
def rules() -> RuleSet:
    return load_rule_files(RULES_DIR)


def test_loader_skips_comments_and_blank_lines(rules: RuleSet) -> None:
    assert rules.disregarded == frozenset({"G4S", "G4S DEMO COMPANY"})
    assert len(rules.patterns[Category.ROUTES]) == 10
    assert len(rules.patterns[Category.TEMPLATE]) == 1
    assert len(rules.patterns[Category.STANDBY]) == 6
    assert len(rules.patterns[Category.ONCE]) == 2


@pytest.mark.parametrize(
    ("company", "disregarded"),
    [
        ("G4S", True),
        (" g4s ", True),
        ("G4S demo company", True),
        ("G4S TRANSPORT", False),
        ("", False),
    ],
)
def test_disregarded_is_an_exact_trimmed_match_in_any_case(
    rules: RuleSet, company: str, disregarded: bool
) -> None:
    assert rules.is_disregarded(company) is disregarded


@pytest.mark.parametrize(
    ("company", "category"),
    [
        ("XPO LOGISTICS", Category.ROUTES),
        ("ARCESE pilot", Category.ROUTES),  # search, not anchored
        ("DTS", Category.ROUTES),
        ("DTS HELLAS", None),  # ^DTS$ is anchored at both ends
        ("TRANSCOM-PHARMA", Category.ROUTES),
        ("Demo Template Co", Category.TEMPLATE),  # case-insensitive search
        ("WUC#1039", Category.STANDBY),
        ("petsas#35", Category.STANDBY),  # upper-cased before matching
        ("  MOTOBOX MOTO X", Category.STANDBY),  # trimmed before matching
        ("MOTOBOX", None),  # needs the '#'
        ("SHOP WUC#1", None),  # standby is matched at the start only
        ("ΔΕΔΔΗΕ ΓΕΝΝΗΤΡΙΕΣ", Category.ONCE),
        ("ACME SA", None),
    ],
)
def test_classify_returns_the_first_matching_category(
    rules: RuleSet, company: str, category: Category | None
) -> None:
    assert rules.classify(company_facts(company), NOV) is category


def test_categories_are_tried_in_plan_order() -> None:
    both = {c: (Pattern.compile("ACME", c),) for c in Category}
    rules = RuleSet(disregarded=frozenset(), patterns=both)
    assert rules.classify(company_facts("ACME"), NOV) is Category.ROUTES
    assert list(Category) == [Category.ROUTES, Category.TEMPLATE, Category.STANDBY, Category.ONCE]


def test_a_pattern_applies_only_within_its_valid_periods() -> None:
    expired = Pattern.compile("ACME", Category.ROUTES, valid_to=Period.parse("2026-10"))
    future = Pattern.compile("ACME", Category.ROUTES, valid_from=Period.parse("2026-12"))
    current = Pattern.compile(
        "ACME",
        Category.TEMPLATE,
        valid_from=Period.parse("2026-11"),
        valid_to=Period.parse("2026-11"),
    )
    rules = RuleSet(
        disregarded=frozenset(),
        patterns={Category.ROUTES: (expired, future), Category.TEMPLATE: (current,)},
    )
    assert rules.classify(company_facts("ACME"), NOV) is Category.TEMPLATE
    assert rules.classify(company_facts("ACME"), Period.parse("2026-12")) is Category.ROUTES


def test_loader_refuses_an_invalid_regex(tmp_path: Path) -> None:
    for name in ("disregarded_companies", "invoiced_once", "templates", "standby_patterns"):
        (tmp_path / f"{name}.txt").write_text("", encoding="utf-8")
    (tmp_path / "invoiced_through_routes.txt").write_text("# c\n^(BROKEN\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"invoiced_through_routes\.txt line 2"):
        load_rule_files(tmp_path)


def test_standby_matches_at_the_start_even_without_a_caret() -> None:
    pattern = Pattern.compile("WUC#", Category.STANDBY)
    assert pattern.matches(company_facts("wuc#1"))
    assert not pattern.matches(company_facts("SHOP WUC#1"))


def test_other_categories_match_anywhere_in_the_name() -> None:
    assert Pattern.compile("XPO", Category.ROUTES).matches(company_facts("THE xpo GROUP"))


@pytest.mark.parametrize(
    ("op", "value", "name", "expected"),
    [
        ("is", "g4s kenya  limited", "G4S Kenya Limited", True),
        ("is", "G4S Kenya", "G4S Kenya Limited", False),
        ("contains", "kenya", "G4S Kenya Limited", True),
        ("starts_with", "kenya", "G4S Kenya Limited", False),
        ("starts_with", "g4s k", " G4S Kenya Limited", True),
        ("contains", "ΑΘΗΝΑ", "Δήμος Αθήνας", True),
    ],
)
def test_a_condition_ignores_case_accents_and_extra_spaces(
    op: Op, value: str, name: str, expected: bool
) -> None:
    rule = Pattern.of(Category.ONCE, [Condition("customer", op, value)])
    assert rule.matches({"customer": (name,)}) is expected


def test_every_condition_must_match_and_one_of_several_values_is_enough() -> None:
    rule = Pattern.of(
        Category.ONCE,
        [Condition("customer", "is", "ACME"), Condition("service", "is", "Google")],
    )
    assert rule.matches({"customer": ("ACME",), "service": ("Basic", "Google")})
    assert not rule.matches({"customer": ("ACME",), "service": ("Basic",)})


def test_a_missing_or_empty_value_never_matches() -> None:
    rule = Pattern.of(Category.ONCE, [Condition("product", "contains", "a")])
    assert not rule.matches({})
    assert not rule.matches({"product": ("",)})


def test_a_company_pattern_still_tests_a_device_without_a_company() -> None:
    assert Pattern.compile("^$", Category.ONCE).matches(company_facts(None))


def test_a_rule_without_conditions_is_refused() -> None:
    with pytest.raises(ValueError, match="no condition"):
        Pattern.of(Category.ONCE, [])


def test_a_pattern_on_another_field_is_refused() -> None:
    with pytest.raises(ValueError, match="3DT company"):
        Pattern.of(Category.ONCE, [Condition("customer", "pattern", "ACME")])


def test_a_value_that_folds_to_nothing_is_refused() -> None:
    with pytest.raises(ValueError, match="empty"):
        Pattern.of(Category.ONCE, [Condition("customer", "contains", " \u0301 ")])


def test_an_empty_pattern_is_refused_because_it_would_match_every_device() -> None:
    with pytest.raises(ValueError, match="empty"):
        Pattern.compile("", Category.ONCE)


def test_disregarded_rows_saved_with_spaces_still_load_and_match_as_they_did() -> None:
    blank, spaced = (
        RuleEntry("disregard", n, "", conditions=(Condition("3dt_company", "is", name),))
        for n, name in enumerate((" ", " ACME "), start=1)
    )
    rules = build_rule_set([blank, spaced])
    assert not rules.is_disregarded("ACME")
