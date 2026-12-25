"""What the AI may choose and what becomes of its answer (ADR 0013). No provider is called."""

import json
from typing import Any

import pytest

from app.dashboards import proposals
from app.dashboards.fields import FIELDS
from app.dashboards.measures import DIMENSIONS, MEASURES


def _w(**given: Any) -> dict[str, Any]:
    """A widget as the AI writes one: every field is there, "" or 0 where it is not used."""
    base = {
        "type": "measure",
        "measure": "",
        "break_down_by": "",
        "months": 0,
        "years": 0,
        "change": "",
        "sort": "",
        "chart": "",
        "rows": 0,
        "filters": [],
        "why": "Because you asked.",
    }
    return base | given


def _f(dimension: str, value: str = "", blank: bool = False) -> dict[str, Any]:
    return {"dimension": dimension, "value": value, "blank": blank}


def _read(*widgets: dict[str, Any], **more: Any) -> proposals.Proposal:
    return proposals.read({"widgets": list(widgets), "not_possible": [], **more})


def test_the_ai_is_told_every_approved_number_and_dimension_and_nothing_else() -> None:
    told = json.loads(proposals.choices())
    assert {m["key"] for m in told["measures"]} == set(MEASURES)
    assert {d["key"] for d in told["dimensions"]} == set(DIMENSIONS)
    assert all(m["counts"] for m in told["measures"]) and all(d["is"] for d in told["dimensions"])
    assert set(told["columns"]) == set(FIELDS) and all(told["columns"].values())
    takes = {m["key"]: m["columns"] for m in told["measures"]}
    assert (takes["devices"], takes["customers_gap"]) == ("all", "none")
    assert takes["connections"] == "only those that start with ax."
    asked = proposals.schema()["properties"]["widgets"]["items"]["properties"]
    assert set(asked["measure"]["enum"]) == {"", *MEASURES}
    assert set(asked["break_down_by"]["enum"]) == {"", *DIMENSIONS, *FIELDS}
    assert asked["months"]["enum"] == [0, 3, 6, 12, 24]
    assert asked["years"]["enum"] == [0, 2, 3, 5]
    assert asked["change"]["enum"] == ["", "previous", "year_before"]


def test_every_object_of_the_schema_is_closed_and_complete() -> None:
    def check(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for v in node.values():
                check(v)
        elif isinstance(node, list):
            for v in node:
                check(v)

    check(proposals.schema())


def test_a_valid_widget_keeps_only_the_settings_that_are_used() -> None:
    got = _read(
        _w(
            measure="unexplained",
            break_down_by="product",
            months=6,
            filters=[_f("region", "greece")],
        ),
        _w(type="connections_b2b"),
        _w(type="top_customers_by_gap", rows=5),
    )
    assert [(w["type"], w["config"]) for w in got["widgets"]] == [
        (
            "measure",
            {
                "measure": "unexplained",
                "break_down_by": "product",
                "months": 6,
                "filters": {"region": "greece"},
            },
        ),
        ("connections_b2b", {}),
        ("top_customers_by_gap", {"n": 5}),
    ]
    assert got["widgets"][0]["why"] == "Because you asked."
    assert got["refused"] == []


def test_the_owners_request_for_growth_by_year_month_and_product() -> None:
    """ "The per year, month and product growth or loss in percentage and values" was answered with
    "Not possible" on 25 December 2026. One widget holds all of it."""
    got = _read(
        _w(measure="connections", break_down_by="product", months=12, years=2, change="previous")
    )
    assert got["refused"] == []
    assert got["widgets"][0]["config"] == {
        "measure": "connections",
        "break_down_by": "product",
        "months": 12,
        "years": 2,
        "change": "previous",
    }


def test_a_column_of_the_files_is_a_split_or_a_filter() -> None:
    got = _read(
        _w(
            measure="connections",
            break_down_by="ax.service_start.year",
            sort="label",
            filters=[_f("ax.billing_frequency", "Ετήσια"), _f("ax.network_provider", blank=True)],
        ),
        _w(measure="connections", break_down_by="unit.make"),  # not in the agreements file
        _w(measure="devices", break_down_by="ax.job_number"),  # it names a connection
        _w(type="top_customers_by_gap", filters=[_f("unit.make", "BMW")]),
    )
    (w,) = got["widgets"]
    assert w["config"] == {
        "measure": "connections",
        "break_down_by": "ax.service_start.year",
        "sort": "label",
        "blank": ["ax.network_provider"],
    }
    assert w["look_up"] == [{"dimension": "ax.billing_frequency", "text": "Ετήσια"}]
    assert [r["reason"] for r in got["refused"]] == [
        "breakdown_not_allowed",
        "unknown_choice",
        "filter_not_allowed",
    ]


def test_an_order_is_kept_for_a_split_and_means_nothing_without_one() -> None:
    falls = {"measure": "td_devices", "change": "year_before", "sort": "change_asc"}
    split, alone = _read(_w(**falls, break_down_by="customer", rows=20), _w(**falls))["widgets"]
    assert split["config"] == {**falls, "break_down_by": "customer", "limit": 20}
    assert alone["config"] == {"measure": "td_devices", "change": "year_before"}


def test_a_name_is_left_for_the_portal_to_look_up() -> None:
    got = _read(
        _w(measure="unexplained", filters=[_f("customer", " Alpha "), _f("region", "greece")])
    )
    (w,) = got["widgets"]
    assert w["config"] == {"measure": "unexplained", "filters": {"region": "greece"}}
    assert w["look_up"] == [{"dimension": "customer", "text": "Alpha"}]


def test_a_blank_filter() -> None:
    (w,) = _read(_w(measure="ax_only", filters=[_f("product", blank=True)]))["widgets"]
    assert w["config"] == {"measure": "ax_only", "blank": ["product"]}


@pytest.mark.parametrize(
    ("widget", "reason"),
    [
        (_w(measure="open_cases", break_down_by="product"), "breakdown_not_allowed"),
        (_w(measure="open_cases", months=12), "months_not_allowed"),
        (_w(measure="open_cases", change="previous"), "months_not_allowed"),
        (_w(measure="devices", years=4), "unknown_choice"),
        (_w(measure="devices", break_down_by="product", sort="change_asc"), "sort_needs_change"),
        (_w(type="connections_b2b", years=2), "months_not_allowed"),
        (_w(type="trend_12m", change="previous"), "months_not_allowed"),
        (_w(measure="open_cases", filters=[_f("customer", "Alpha")]), "filter_not_allowed"),
        (_w(measure="unexplained", filters=[_f("outcome", "ax_only")]), "outcome_fixed_by_measure"),
        (
            _w(measure="devices", break_down_by="customer", filters=[_f("customer", "A")]),
            "already_filtered",
        ),
        (_w(measure="devices", filters=[_f("customer", blank=True)]), "never_blank"),
        (_w(measure="revenue"), "unknown_choice"),
        (_w(measure=""), "unknown_choice"),
        (_w(type="pie"), "unknown_choice"),
        (_w(measure="devices", months=7), "unknown_choice"),
        (_w(measure="devices", filters=[_f("region", "mars")]), "unknown_choice"),
        (_w(measure="devices", filters=[_f("business_line", "42")]), "unknown_choice"),
        (_w(measure="devices", filters=[_f("customer", "  ")]), "unknown_choice"),
        # Two values of one dimension: a widget takes one, and must not quietly drop the other.
        (
            _w(measure="devices", filters=[_f("customer", "A"), _f("customer", "B")]),
            "one_value_only",
        ),
        # A setting the type does not have is refused, not dropped: the number would mean another.
        (_w(type="connections_b2b", filters=[_f("customer", "A")]), "filter_not_allowed"),
        (_w(type="trend_12m", break_down_by="product"), "breakdown_not_allowed"),
        (_w(type="top_customers_by_gap", months=6), "months_not_allowed"),
        (
            _w(type="top_customers_by_gap", filters=[_f("product", blank=True)]),
            "filter_not_allowed",
        ),
    ],
)
def test_what_is_not_approved_is_refused_with_its_reason(
    widget: dict[str, Any], reason: str
) -> None:
    got = _read(widget)
    assert got["widgets"] == []
    assert [r["reason"] for r in got["refused"]] == [reason]


def test_a_chart_that_does_not_fit_is_left_to_the_portal() -> None:
    (w,) = _read(_w(measure="devices", break_down_by="product", months=6, chart="bar"))["widgets"]
    assert w["config"] == {"measure": "devices", "break_down_by": "product", "months": 6}


def test_at_most_eight_widgets_and_what_is_not_possible_is_passed_on() -> None:
    no = [{"what": "Revenue by customer", "why": "The portal has no euro figures."}]
    got = _read(*[_w(measure="devices")] * 11, not_possible=no)
    assert (len(got["widgets"]), got["left_out"]) == (8, 3)
    assert got["not_possible"] == no


def test_an_answer_of_another_shape_is_an_error() -> None:
    with pytest.raises((KeyError, TypeError)):
        proposals.read({"text": "sorry"})
