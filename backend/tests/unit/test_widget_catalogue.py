"""Widget catalogue (phase-6 spec, ADR 0006): a fixed set of types, each with a versioned config
schema and filters limited to the catalogue's dimensions."""

import pytest
from pydantic import ValidationError

from app.dashboards.catalogue import (
    DEFAULT_LAYOUT,
    DIMENSIONS,
    WIDGETS,
    UnknownWidget,
    validate_widget,
)


def test_the_catalogue_has_the_ten_types() -> None:
    assert set(WIDGETS) == {
        "kpi_card",
        "outcome_bar",
        "trend_12m",
        "top_customers_by_gap",
        "unexplained_matrix",
        "import_status",
        "device_list",
        "connections_by_product",
        "connections_b2b",
        "connections_b2c",
    }


def test_the_dimensions_are_the_eight_of_adr_0006_and_those_of_adr_0016_and_0017() -> None:
    assert DIMENSIONS == (
        "customer",
        "company",
        "product",
        "service",
        "region",
        "business_line",
        "unit_status",
        "outcome",
        "category",
        "distributor",
    )


def test_a_kpi_card_with_every_dimension_is_valid() -> None:
    config = {
        "kpi": "matched",
        "filters": {
            "customer": "542655552",
            "company": "PKEA_BBP",
            "product": "SFM",
            "service": "Google",
            "region": "greece",
            "business_line": "41",
            "unit_status": "Active",
            "outcome": "unexplained",
            "category": "example-group",
            "distributor": "3",
        },
    }
    validate_widget("kpi_card", 1, config)


def test_a_filter_outside_the_dimensions_is_refused() -> None:
    with pytest.raises(ValidationError):
        validate_widget("kpi_card", 1, {"kpi": "matched", "filters": {"plate": "x"}})


def test_a_filter_value_outside_its_dimension_is_refused() -> None:
    with pytest.raises(ValidationError):
        validate_widget("kpi_card", 1, {"kpi": "matched", "filters": {"region": "mars"}})


def test_an_unknown_kpi_is_refused() -> None:
    with pytest.raises(ValidationError):
        validate_widget("kpi_card", 1, {"kpi": "revenue"})


def test_an_extra_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        validate_widget("outcome_bar", 1, {"colour": "red"})


def test_top_customers_n_is_between_1_and_50() -> None:
    assert validate_widget("top_customers_by_gap", 1, {}).model_dump()["n"] == 10
    for bad in (0, 51):
        with pytest.raises(ValidationError):
            validate_widget("top_customers_by_gap", 1, {"n": bad})


def test_import_status_and_trend_take_no_filters() -> None:
    for name in ("import_status", "trend_12m"):
        assert WIDGETS[name].dimensions == ()
        with pytest.raises(ValidationError):
            validate_widget(name, 1, {"filters": {"customer": "x"}})


@pytest.mark.parametrize(("name", "version"), [("pie", 1), ("kpi_card", 2)])
def test_an_unknown_type_or_version_is_unknown_widget(name: str, version: int) -> None:
    with pytest.raises(UnknownWidget):
        validate_widget(name, version, {})


def test_a_measure_takes_3_6_12_or_24_months_and_older_settings_have_none() -> None:
    assert validate_widget("measure", 1, {"measure": "unexplained"}).model_dump()["months"] is None
    for n in (3, 6, 12, 24):
        config = {"measure": "unexplained", "months": n}
        assert validate_widget("measure", 1, config).model_dump()["months"] == n
    for bad in (0, 7, 36, "12"):
        with pytest.raises(ValidationError):
            validate_widget("measure", 1, {"measure": "unexplained", "months": bad})


def test_the_default_layout_is_plan_7_2_and_validates() -> None:
    widgets = DEFAULT_LAYOUT["widgets"]
    for w in widgets:
        validate_widget(w["type"], w["version"], w["config"])
    assert [w["type"] for w in widgets] == [
        *["kpi_card"] * 6,
        "outcome_bar",
        "trend_12m",
        "top_customers_by_gap",
        "unexplained_matrix",
        "import_status",
    ]
    assert [w["config"]["kpi"] for w in widgets[:6]] == [
        "td_devices",
        "matched",
        "unexplained",
        "ended_line_still_invoiced",
        "ax_only",
        "active_not_billed",
    ]
    assert widgets[8]["config"]["n"] == 10
    assert len({w["id"] for w in widgets}) == len(widgets)
    for w in widgets:
        assert {"x", "y", "w", "h"} <= set(w)
        assert 0 <= w["x"] and w["x"] + w["w"] <= 12
