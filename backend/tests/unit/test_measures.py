"""The approved-measure registry (ADR 0012): what each measure allows, and its texts."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.dashboards.catalogue import RefusedWidget, validate_widget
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
    # ADR 0014
    "connections",
    "subscriptions",
}


def test_the_registry_holds_the_measures_of_adr_0012() -> None:
    assert set(MEASURES) == APPROVED
    assert len(DIMENSIONS) == 10  # the eight, and those of ADR 0016 and 0017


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


@pytest.mark.parametrize(
    ("config", "code"),
    [
        ({"measure": "connections", "break_down_by": "product", "months": 12, "years": 2}, None),
        ({"measure": "connections", "break_down_by": "product", "change": "previous"}, None),
        ({"measure": "subscriptions", "break_down_by": "business_line"}, None),
        ({"measure": "unexplained", "years": 5, "change": "year_before", "chart": "bar"}, None),
        ({"measure": "match_pct", "months": 3, "change": "previous"}, None),
        ({"measure": "devices", "break_down_by": "customer", "change": "previous",
          "sort": "change_asc"}, None),
        ({"measure": "open_cases", "years": 2}, "months_not_allowed"),
        ({"measure": "open_cases", "change": "previous"}, "months_not_allowed"),
        ({"measure": "devices", "years": 2, "chart": "number"}, "chart_needs_no_months"),
        ({"measure": "devices", "change": "previous", "chart": "number"}, "chart_needs_no_change"),
        ({"measure": "devices", "break_down_by": "product", "change": "previous", "chart": "bar"},
         "change_split_needs_table"),
        ({"measure": "devices", "break_down_by": "product", "months": 3, "sort": "change_desc"},
         "sort_needs_change"),
        ({"measure": "connections", "break_down_by": "outcome"}, "breakdown_not_allowed"),
        ({"measure": "connections", "filters": {"region": "greece"}}, "filter_not_allowed"),
    ],
)  # fmt: skip
def test_growth_and_years_are_allowed_or_refused_with_their_reason(
    config: dict[str, Any], code: str | None
) -> None:
    if code is None:
        validate_widget("measure", 1, config)
        return
    with pytest.raises(RefusedWidget) as refused:
        validate_widget("measure", 1, config)
    assert refused.value.reason == code


@pytest.mark.parametrize("lang", ["el", "en"])
def test_every_measure_has_a_name_and_a_definition(lang: str) -> None:
    texts = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))["dashboards"]
    for key in MEASURES:
        assert texts["kpi"].get(key), key
        assert texts["measure"].get(key), key
    for key in DIMENSIONS:
        assert texts["dimension"].get(key), key


@pytest.mark.parametrize("key", ["category", "distributor"])
def test_what_a_run_adds_splits_and_filters_devices_but_not_connections(key: str) -> None:
    assert key in MEASURES["devices"].breakdowns
    assert key in MEASURES["match_pct"].filters
    assert key not in MEASURES["connections"].splits
    assert key not in MEASURES["subscriptions"].takes
