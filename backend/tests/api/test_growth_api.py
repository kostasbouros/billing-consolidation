"""Growth, years, connections and subscriptions as measures (ADR 0014).

Hand values: tests/fixtures/EXPECTED.md, "Growth".
"""

from datetime import date
from typing import Any

import pytest

from app.api.deps import get_builder_enabled
from tests.api.portal import Portal
from tests.api.test_connections_api import _earlier_file
from tests.api.test_publish_lock_api import _ran
from tests.api.test_team_kpis_api import _september
from tests.api.test_widget_data_api import _data


@pytest.fixture
def run_id(portal: Portal) -> int:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    return _ran(portal)


def _ask(portal: Portal, run_id: int, role: str = "analyst", **config: Any) -> dict[str, Any]:
    widget = {"id": "m1", "type": "measure", "version": 1, "config": config}
    with portal.client(role) as c:
        (result,) = _data(c, run_id, widget)
    assert result["status"] == "ok", result
    data: dict[str, Any] = result["data"]
    return data


def _earlier_files(portal: Portal, run_id: int) -> None:
    october = _earlier_file(
        portal,
        run_id,
        date(2026, 10, 1),
        "DELETE FROM staging.ax_agreement_line WHERE batch_id = :b AND product = 'WITH U CAR'",
    )
    assert portal.query(
        "UPDATE staging.ax_agreement_line SET product = 'OLD PRODUCT' "
        "WHERE batch_id = :b AND product = 'CIT' RETURNING 1",
        b=october,
    )
    _earlier_file(
        portal,
        run_id,
        date(2025, 12, 1),
        "DELETE FROM staging.ax_agreement_line WHERE batch_id = :b AND product = 'SVT'",
    )


def _columns(data: dict[str, Any]) -> list[tuple[Any, ...]]:
    keys = ("period", "year", "value", "compared_with", "change", "percent")
    return [tuple(m[k] for k in keys) for m in data["months"]]


def _rows(data: dict[str, Any]) -> dict[str | None, tuple[Any, ...]]:
    return {r["label"]: (r["counts"], r["changes"], r["percents"]) for r in data["table"]}


def test_the_owners_request_growth_by_year_month_and_product(portal: Portal, run_id: int) -> None:
    _earlier_files(portal, run_id)
    got = _ask(
        portal,
        run_id,
        measure="connections",
        break_down_by="product",
        months=3,
        years=2,
        change="previous",
    )
    assert got["chart"] == "table"
    assert _columns(got) == [
        ("2026-10", None, 137, None, None, None),
        ("2026-11", None, 146, "2026-10", 9, 6.6),
        ("2025-12", 2025, 144, None, None, None),
        ("2026-11", 2026, 146, "2025-12", 2, 1.4),
    ]
    rows = _rows(got)
    assert list(rows)[:2] == ["SFM", "WITH U MOTO"]  # the largest of the newest month
    none = [None, None]
    assert rows["WITH U CAR"] == ([0, 9, 9, 9], [None, 9, None, 0], [*none, None, 0.0])
    assert rows["OLD PRODUCT"] == ([12, 0, 0, 0], [None, -12, None, 0], [None, -100.0, *none])
    assert rows["CIT"] == ([0, 12, 12, 12], [None, 12, None, 0], [*none, None, 0.0])
    assert rows["SVT"] == ([2, 2, 0, 2], [None, 0, None, 2], [None, 0.0, *none])


def test_subscriptions_over_the_years_without_a_split(portal: Portal, run_id: int) -> None:
    _earlier_files(portal, run_id)
    got = _ask(portal, run_id, measure="subscriptions", months=3, years=2, change="previous")
    assert (got["chart"], got["table"], got["value"]) == ("bar", [], 233)
    assert _columns(got) == [
        ("2026-10", None, 210, None, None, None),
        ("2026-11", None, 233, "2026-10", 23, 11.0),
        ("2025-12", 2025, 231, None, None, None),
        ("2026-11", 2026, 233, "2025-12", 2, 0.9),
    ]


def test_connections_of_the_month_have_no_list_and_equal_the_ready_widget(
    portal: Portal, run_id: int
) -> None:
    got = _ask(portal, run_id, measure="connections", break_down_by="product")
    assert (got["value"], got["previous"], got["parts_add_up"]) == (146, None, False)
    assert got["opens"]["count"] is None
    assert {r["label"]: r["count"] for r in got["rows"]} == {
        "SFM": 90,
        "WITH U MOTO": 22,
        "CIT": 12,
        "SAM": 9,
        "WITH U CAR": 9,
        "SVT": 2,
        "International Markets": 1,
        "SSC": 1,
    }
    _earlier_files(portal, run_id)
    assert _ask(portal, run_id, measure="connections")["previous"] == 137
    line_49 = {"business_line": "49"}
    assert _ask(portal, run_id, measure="subscriptions", filters=line_49)["value"] == 103


def test_the_rest_is_other_only_where_the_parts_add_up(portal: Portal, run_id: int) -> None:
    two: dict[str, Any] = {"break_down_by": "product", "limit": 2}
    got = _ask(portal, run_id, measure="subscriptions", **two)
    # SFM 103 and WITH U MOTO 71 of 233.
    assert [(r["kind"], r["count"]) for r in got["rows"]] == [
        ("value", 103),
        ("value", 71),
        ("other", 59),
    ]
    got = _ask(portal, run_id, measure="connections", **two)
    assert [(r["kind"], r["count"]) for r in got["rows"]] == [("value", 90), ("value", 22)]
    assert got["rows_not_shown"] == 6


def test_growth_alone_shows_the_month_on_screen_the_largest_fall_first(
    portal: Portal, run_id: int
) -> None:
    _earlier_files(portal, run_id)
    got = _ask(
        portal,
        run_id,
        measure="connections",
        break_down_by="product",
        change="previous",
        sort="change_asc",
        limit=1,
    )
    assert _columns(got) == [("2026-11", None, 146, "2026-10", 9, 6.6)]
    assert _rows(got) == {"OLD PRODUCT": ([0], [-12], [-100.0])}
    rise = _ask(
        portal,
        run_id,
        measure="connections",
        break_down_by="product",
        change="previous",
        sort="change_desc",
        limit=2,
    )
    assert list(_rows(rise)) == ["CIT", "WITH U CAR"]  # +12, +9


def test_devices_against_the_same_month_a_year_before(portal: Portal, run_id: int) -> None:
    _september(portal, run_id)
    gap = _ask(portal, run_id, measure="unexplained", months=3, change="previous")
    assert [c[3:] for c in _columns(gap)] == [(None, None, None)] * 3
    portal.query(
        "INSERT INTO core.period (period) VALUES ('2025-11-01') ON CONFLICT DO NOTHING RETURNING 1"
    )
    portal.query(
        "UPDATE recon.recon_run SET period = '2025-11-01' WHERE period = '2026-09-01' RETURNING 1"
    )
    got = _ask(portal, run_id, measure="unexplained", months=3, years=2, change="year_before")
    assert _columns(got) == [
        ("2026-11", None, 22, "2025-11", 12, 120.0),
        ("2025-11", 2025, 10, None, None, None),
        ("2026-11", 2026, 22, "2025-11", 12, 120.0),
    ]
    points = _ask(portal, run_id, measure="match_pct", change="year_before")
    assert _columns(points) == [("2026-11", None, 66.88, "2025-11", -9.21, None)]


def test_an_unconfirmed_file_is_not_a_month(portal: Portal, run_id: int) -> None:
    _earlier_file(portal, run_id, date(2026, 10, 1), "", status="needs_review")
    got = _ask(portal, run_id, measure="connections", months=3, change="previous")
    assert _columns(got) == [("2026-11", None, 146, None, None, None)]


def test_a_line_without_a_product_is_blank(portal: Portal, run_id: int) -> None:
    portal.query(
        "UPDATE staging.ax_agreement_line SET product = ' ' WHERE product = 'SVT' RETURNING 1"
    )
    got = _ask(portal, run_id, measure="subscriptions", break_down_by="product")
    assert (got["rows"][-1]["kind"], got["rows"][-1]["count"]) == ("blank", 2)


def test_a_line_in_two_files_of_a_month_counts_once_under_any_spelling(
    portal: Portal, run_id: int
) -> None:
    """The second file repeats November, but for one line: another agreement, no job, and its
    product spelt in its own way."""
    second = _earlier_file(
        portal,
        run_id,
        date(2026, 11, 1),
        "UPDATE staging.ax_agreement_line SET agreement = 'NEW', job_number = ' ', "
        "product = ' with u  moto ' WHERE batch_id = :b AND id = "
        "(SELECT min(id) FROM staging.ax_agreement_line WHERE batch_id = :b)",
    )
    portal.query(
        "UPDATE recon.recon_run SET ax_batch_ids = ax_batch_ids || CAST(:b AS bigint) "
        "WHERE id = :r RETURNING 1",
        b=second,
        r=run_id,
    )
    for measure, total, moto in (("connections", 146, 22), ("subscriptions", 234, 72)):
        got = _ask(portal, run_id, measure=measure, break_down_by="product")
        assert got["value"] == total
        assert {r["label"]: r["count"] for r in got["rows"]}["WITH U MOTO"] == moto
