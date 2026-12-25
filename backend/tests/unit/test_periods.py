"""Which months and years a widget shows, and what each is compared with (ADR 0014)."""

from datetime import date

from app.dashboards.periods import Column, columns

NOV = date(2026, 11, 1)


def _m(year: int, month: int) -> date:
    return date(year, month, 1)


def test_months_are_compared_with_the_month_before_even_one_that_is_not_shown() -> None:
    loaded = {_m(2026, m) for m in (8, 9, 10, 11)}
    assert columns(NOV, loaded, 3, None, "previous") == [
        Column(_m(2026, 9), None, _m(2026, 8)),
        Column(_m(2026, 10), None, _m(2026, 9)),
        Column(NOV, None, _m(2026, 10)),
    ]


def test_a_missing_month_keeps_its_place_and_nothing_is_compared_with_it() -> None:
    loaded = {_m(2026, 9), NOV}
    assert columns(NOV, loaded, 3, None, "previous") == [
        Column(_m(2026, 9), None, None),
        Column(_m(2026, 10), None, None),
        Column(NOV, None, None),
    ]


def test_the_same_month_a_year_before() -> None:
    loaded = {_m(2025, 11), _m(2026, 10), NOV}
    assert columns(NOV, loaded, 3, None, "year_before") == [
        Column(_m(2026, 10), None, None),
        Column(NOV, None, _m(2025, 11)),
    ]


def test_a_year_is_its_last_loaded_month_compared_with_that_of_the_year_before() -> None:
    loaded = {_m(2024, 12), _m(2025, 10), _m(2025, 12), _m(2026, 9), NOV}
    assert columns(NOV, loaded, None, 2, "previous") == [
        Column(_m(2025, 12), 2025, _m(2024, 12)),
        Column(NOV, 2026, _m(2025, 12)),
    ]


def test_a_year_without_any_month_keeps_its_place() -> None:
    assert columns(NOV, {_m(2024, 12), NOV}, None, 5, "previous") == [
        Column(_m(2024, 12), 2024, None),
        Column(None, 2025, None),
        Column(NOV, 2026, None),
    ]


def test_months_and_years_together_and_without_a_comparison() -> None:
    loaded = {_m(2025, 12), _m(2026, 10), NOV}
    assert columns(NOV, loaded, 3, 2, None) == [
        Column(_m(2026, 10), None, None),
        Column(NOV, None, None),
        Column(_m(2025, 12), 2025, None),
        Column(NOV, 2026, None),
    ]


def test_growth_alone_is_the_month_on_screen_and_later_months_never_count() -> None:
    loaded = {_m(2026, 10), NOV, _m(2026, 12)}
    assert columns(NOV, loaded, None, None, "previous") == [Column(NOV, None, _m(2026, 10))]
    assert columns(NOV, loaded, None, 2, None) == [Column(NOV, 2026, None)]


def test_months_before_the_first_one_shown_do_not_bring_empty_columns() -> None:
    """August is loaded but outside the three months; September and October are not loaded."""
    assert columns(NOV, {_m(2026, 8), NOV}, 3, None, "previous") == [Column(NOV, None, None)]
