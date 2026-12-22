"""Widget catalogue (phase-6 spec, ADR 0006): a fixed set of types, each with a versioned config
schema and filters limited to the catalogue's dimensions."""

import pytest
from pydantic import ValidationError

from app.dashboards.catalogue import DIMENSIONS, WIDGETS, UnknownWidget, validate_widget


def test_the_catalogue_has_the_seven_types() -> None:
    assert set(WIDGETS) == {
        "kpi_card",
        "outcome_bar",
        "trend_12m",
        "top_customers_by_gap",
        "unexplained_matrix",
        "import_status",
        "device_list",
    }


def test_the_dimensions_are_the_eight_of_adr_0006() -> None:
    assert DIMENSIONS == (
        "customer",
        "company",
        "product",
        "service",
        "region",
        "business_line",
        "unit_status",
        "outcome",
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
