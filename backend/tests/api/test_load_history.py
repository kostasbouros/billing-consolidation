"""app.db.load_history: dash_history.csv into period_kpi (Phase 4 spec)."""

import asyncio
from datetime import date
from pathlib import Path

import pytest

from app.db.load_history import HistoryFileError, load_history
from tests.api.portal import Portal
from tests.unit.test_history_file import HEADER, OCT, SEP

NOV_ROW = "2026-11,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1,1"
KPIS_SQL = (
    "SELECT period, run_id, td_units, ax_units, matched, td_only, ax_only, routes, templates,"
    " standby, once, name_matched, probable_swaps, td_only_name_match, ax_only_name_match,"
    " td_only_silent_90d, ax_vehicles_without_serial, customers_ok, customers_gap,"
    " customers_routes, ended_line_still_invoiced, match_pct FROM recon.period_kpi ORDER BY period"
)


def _csv(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "dash_history.csv"
    path.write_text("\n".join([HEADER, *rows]) + "\n", encoding="utf-8")
    return path


def _published_november(portal: Portal) -> int:
    nov = date(2026, 11, 1)
    portal.query("INSERT INTO core.period (period) VALUES (:p) RETURNING id", p=nov)
    ((run_id,),) = portal.query(
        "INSERT INTO recon.recon_run (period, status, engine_version) VALUES"
        " (:p, 'published', '1') RETURNING id",
        p=nov,
    )
    portal.query(
        "INSERT INTO recon.period_kpi (period, run_id, td_units) VALUES (:p, :r, 169) RETURNING id",
        p=nov,
        r=run_id,
    )
    return int(run_id)


def test_rows_load_and_a_second_load_changes_nothing(portal: Portal, tmp_path: Path) -> None:
    path = _csv(tmp_path, OCT, SEP)
    report = asyncio.run(load_history(portal.sm, path))
    assert (report.loaded, report.skipped) == (["2026-09", "2026-10"], [])
    first = portal.query(KPIS_SQL)
    assert first == [
        (date(2026, 9, 1), None, 290, 240, 190, 41, 11, 5, 4, 3, 2, 6, 7, 1, 1, 8, 9, 61, 31, 2)
        + (None, None),
        (date(2026, 10, 1), None, 300, 250, 200, 40, 10, 5, 4, 3, 2, 6, 7, 1, 1, 8, 9, 60, 30, 2)
        + (None, None),
    ]
    asyncio.run(load_history(portal.sm, path))
    assert portal.query(KPIS_SQL) == first


def test_a_reload_with_new_counts_updates_a_history_month(portal: Portal, tmp_path: Path) -> None:
    asyncio.run(load_history(portal.sm, _csv(tmp_path, OCT)))
    asyncio.run(load_history(portal.sm, _csv(tmp_path, OCT.replace(",300,", ",301,"))))
    assert portal.query("SELECT td_units FROM recon.period_kpi") == [(301,)]


def test_a_month_with_a_published_run_is_skipped_and_reported(
    portal: Portal, tmp_path: Path
) -> None:
    run_id = _published_november(portal)
    report = asyncio.run(load_history(portal.sm, _csv(tmp_path, OCT, NOV_ROW)))
    assert (report.loaded, report.skipped) == (["2026-10"], ["2026-11"])
    assert portal.query(
        "SELECT period, run_id, td_units FROM recon.period_kpi ORDER BY period"
    ) == [(date(2026, 10, 1), None, 300), (date(2026, 11, 1), run_id, 169)]


def test_a_bad_file_loads_nothing(portal: Portal, tmp_path: Path) -> None:
    bad = _csv(tmp_path, OCT, SEP.replace(",290,", ",many,"))
    with pytest.raises(HistoryFileError, match="td_units"):
        asyncio.run(load_history(portal.sm, bad))
    assert portal.query("SELECT count(*) FROM recon.period_kpi") == [(0,)]
