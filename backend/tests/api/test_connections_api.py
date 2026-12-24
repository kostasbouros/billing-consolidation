"""The Connections dashboard's data. Hand values: tests/fixtures/EXPECTED.md, Connections."""

from datetime import date
from typing import Any

import pytest

from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_widget_data_api import _data

NOVEMBER = date(2026, 11, 1)


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def _widget(portal: Portal, run_id: int, type_: str) -> dict[str, Any]:
    with portal.client("analyst") as c:
        (result,) = _data(c, run_id, {"id": "w", "type": type_, "version": 1, "config": {}})
    assert result["status"] == "ok", result
    data: dict[str, Any] = result["data"]
    return data


def _earlier_file(
    portal: Portal, run_id: int, period: date, change: str, *, status: str = "ready"
) -> int:
    """November's agreements as the file of an earlier month with no run, then changed."""
    portal.query(
        "INSERT INTO core.period (period) VALUES (:p) ON CONFLICT DO NOTHING RETURNING 1", p=period
    )
    ((batch,),) = portal.query(
        "INSERT INTO staging.import_batch "
        "(source_type, period, original_filename, sha256, size_bytes, status) "
        "VALUES ('ax', :p, 'x.xlsx', :s, 1, :st) RETURNING id",
        p=period,
        s=f"{period}{status}",
        st=status,
    )
    portal.query(
        "INSERT INTO staging.ax_agreement_line "
        "(batch_id, source_row, ax_entity, agreement, line_no, job_number, product) "
        "SELECT :b, source_row, ax_entity, agreement, line_no, job_number, product "
        "FROM staging.ax_agreement_line l "
        "JOIN recon.recon_run r ON l.batch_id = ANY(r.ax_batch_ids) WHERE r.id = :r RETURNING 1",
        b=batch,
        r=run_id,
    )
    if change:
        assert portal.query(f"{change} RETURNING 1", b=batch)
    return int(batch)


def _row(data: dict[str, Any], period: str) -> list[Any]:
    (row,) = [m for m in data["months"] if m["period"] == period]
    return [row[k] for k in ("opening", "new", "disconnected", "closing", "churn")]


def test_products_equal_the_hand_counts(portal: Portal, run_id: int) -> None:
    data = _widget(portal, run_id, "connections_by_product")
    keys = ("product", "td", "ax", "subscriptions", "subscriptions_49", "subscriptions_41")
    assert [tuple(p[k] for k in keys) for p in data["products"]] == [
        ("CIT", 8, 12, 18, 13, 5),
        ("International Markets", 0, 1, 1, 1, 0),
        ("PEOPLE", 2, 0, 0, 0, 0),
        ("SAM", 13, 9, 14, 4, 10),
        ("SFM", 90, 90, 103, 55, 48),
        ("SSC", 7, 1, 1, 1, 0),
        ("SVT", 0, 2, 2, 0, 2),
        ("WITH U CAR", 10, 9, 23, 7, 16),
        ("WITH U MOTO", 29, 22, 71, 22, 49),
        (None, 10, 0, 0, 0, 0),
    ]
    assert tuple(data["total"][k] for k in keys) == (None, 169, 146, 233, 103, 130)


def test_the_first_month_loaded_has_a_closing_and_nothing_to_compare(
    portal: Portal, run_id: int
) -> None:
    for type_, closing in (("connections_b2b", 115), ("connections_b2c", 31)):
        data = _widget(portal, run_id, type_)
        assert [m["period"] for m in data["months"]] == [f"2026-{m:02d}" for m in range(1, 12)]
        assert _row(data, "2026-10") == [None] * 5
        assert _row(data, "2026-11") == [None, None, None, closing, None]
        assert data["year"] == {"new": None, "disconnected": None, "churn": None}


def test_an_earlier_month_needs_only_its_confirmed_agreements(portal: Portal, run_id: int) -> None:
    """October had no WITH U CAR (9), and two of November's SFM jobs under other numbers."""
    october = _earlier_file(
        portal,
        run_id,
        date(2026, 10, 1),
        "DELETE FROM staging.ax_agreement_line WHERE batch_id = :b AND product = 'WITH U CAR'",
    )
    renamed = portal.query(
        "UPDATE staging.ax_agreement_line SET job_number = 'OLD-' || job_number "
        "WHERE batch_id = :b AND job_number IN (SELECT DISTINCT job_number "
        "FROM staging.ax_agreement_line WHERE batch_id = :b AND product = 'SFM' "
        "ORDER BY 1 LIMIT 2) RETURNING 1",
        b=october,
    )
    assert renamed
    b2c = _widget(portal, run_id, "connections_b2c")
    assert _row(b2c, "2026-10") == [None, None, None, 22, None]
    assert _row(b2c, "2026-11") == [22, 9, 0, 31, 0]
    b2b = _widget(portal, run_id, "connections_b2b")
    # 2 of 115: 1.739 %, for the month on its closing and for the year on its first opening
    assert _row(b2b, "2026-11") == [115, 2, 2, 115, 1.74]
    assert b2b["year"] == {"new": 2, "disconnected": 2, "churn": 1.74}


def test_a_month_without_a_file_breaks_the_comparison(portal: Portal, run_id: int) -> None:
    """September and November are loaded, October is not: no month is compared with September."""
    _earlier_file(portal, run_id, date(2026, 9, 1), "")
    data = _widget(portal, run_id, "connections_b2b")
    assert _row(data, "2026-09") == [None, None, None, 115, None]
    assert _row(data, "2026-10") == [115, None, None, None, None]
    assert _row(data, "2026-11") == [None, None, None, 115, None]
    assert data["year"]["new"] is None


def test_an_unconfirmed_file_does_not_count(portal: Portal, run_id: int) -> None:
    _earlier_file(portal, run_id, date(2026, 10, 1), "", status="needs_review")
    assert _row(_widget(portal, run_id, "connections_b2b"), "2026-10") == [None] * 5


def test_a_line_in_two_files_counts_once_and_one_without_a_job_is_no_connection(
    portal: Portal, run_id: int
) -> None:
    second = _earlier_file(
        portal,
        run_id,
        NOVEMBER,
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
    data = _widget(portal, run_id, "connections_by_product")
    assert (data["total"]["ax"], data["total"]["subscriptions"]) == (146, 234)
    (moto,) = [p for p in data["products"] if (p["product"] or "").upper() == "WITH U MOTO"]
    assert (moto["ax"], moto["subscriptions"]) == (22, 72)
    assert _row(_widget(portal, run_id, "connections_b2c"), "2026-11")[3] == 31
