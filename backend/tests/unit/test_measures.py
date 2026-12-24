"""The approved-measure registry (ADR 0012): what each measure allows, and its texts."""

import json
from pathlib import Path

import pytest

from app.dashboards.measures import DIMENSIONS, MEASURES, refusal

I18N = Path(__file__).resolve().parents[3] / "frontend" / "src" / "i18n"
APPROVED = {
    "devices",
    "td_devices",
    "matched",
    "unexplained",
    "ended_line_still_invoiced",
    "ax_only",
    "new_unexplained",
    "stuck_unexplained",
    "silent_unexplained",
    "probable_swaps",
    "match_pct",
    "customers_gap",
    "overdue_lines",
    "active_not_billed",
    "open_cases",
}


def test_the_registry_holds_the_measures_of_adr_0012() -> None:
    assert set(MEASURES) == APPROVED
    assert len(DIMENSIONS) == 8


def test_a_measure_that_fixes_the_outcome_neither_splits_nor_filters_by_it() -> None:
    for key in ("unexplained", "ax_only", "ended_line_still_invoiced", "new_unexplained"):
        assert set(DIMENSIONS) - set(MEASURES[key].breakdowns) == {"outcome"}, key
        assert set(DIMENSIONS) - set(MEASURES[key].filters) == {"outcome"}, key
    assert set(MEASURES["matched"].breakdowns) == set(DIMENSIONS)
    assert MEASURES["match_pct"].breakdowns == ()
    assert set(MEASURES["match_pct"].filters) == set(DIMENSIONS)
    assert MEASURES["customers_gap"].filters == ()


@pytest.mark.parametrize(
    ("measure", "split", "filters", "blank", "chart", "code"),
    [
        ("unexplained", "product", {"region": "greece"}, (), "bar", None),
        ("unexplained", None, {}, (), "number", None),
        ("unexplained", None, {}, ("product",), None, None),
        ("open_cases", "product", {}, (), None, "breakdown_not_allowed"),
        ("match_pct", "product", {}, (), None, "breakdown_not_allowed"),
        ("open_cases", None, {"product": "SFM"}, (), None, "filter_not_allowed"),
        ("open_cases", None, {}, ("product",), None, "filter_not_allowed"),
        ("devices", None, {}, ("customer",), None, "never_blank"),
        ("unexplained", "outcome", {}, (), None, "outcome_fixed_by_measure"),
        ("unexplained", None, {"outcome": "ax_only"}, (), None, "outcome_fixed_by_measure"),
        ("unexplained", None, {}, (), "bar", "chart_needs_split"),
        ("unexplained", None, {}, (), "table", "chart_needs_split"),
        ("unexplained", "product", {}, (), "number", "chart_needs_no_split"),
        ("devices", "service", {"service": "Google"}, (), None, "already_filtered"),
        ("devices", "service", {}, ("service",), None, "already_filtered"),
        ("devices", None, {"product": "SFM"}, ("product",), None, "blank_and_value"),
    ],
)
def test_a_combination_is_allowed_or_refused_with_its_reason(
    measure: str,
    split: str | None,
    filters: dict[str, str],
    blank: tuple[str, ...],
    chart: str | None,
    code: str | None,
) -> None:
    assert refusal(MEASURES[measure], split, filters, blank, chart) == code


@pytest.mark.parametrize(
    ("measure", "split", "chart", "code"),
    [
        ("unexplained", None, None, None),
        ("unexplained", None, "bar", None),
        ("unexplained", None, "table", None),
        ("unexplained", None, "number", "chart_needs_no_months"),
        ("unexplained", "product", None, None),
        ("unexplained", "product", "table", None),
        ("unexplained", "product", "bar", "months_split_needs_table"),
        ("match_pct", None, "bar", None),
        ("match_pct", "product", None, "breakdown_not_allowed"),
        ("customers_gap", None, None, "months_not_allowed"),
        ("overdue_lines", None, None, "months_not_allowed"),
        ("active_not_billed", None, None, "months_not_allowed"),
        ("open_cases", None, None, "months_not_allowed"),
    ],
)
def test_months_are_for_device_numbers_and_match_percent(
    measure: str, split: str | None, chart: str | None, code: str | None
) -> None:
    assert refusal(MEASURES[measure], split, {}, (), chart, months=12) == code


@pytest.mark.parametrize("lang", ["el", "en"])
def test_every_measure_has_a_name_and_a_definition(lang: str) -> None:
    texts = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))["dashboards"]
    for key in MEASURES:
        assert texts["kpi"].get(key), key
        assert texts["measure"].get(key), key
    for key in DIMENSIONS:
        assert texts["dimension"].get(key), key
