"""Load test (ADR 0012): dashboards of measures on twelve months at the real files' size.

The fixture month's result rows are copied in the database SCALE times with a suffix on each key,
then the whole month is copied to the eleven before it: about 18,000 invoice devices a month.
Faster than importing twelve months (test_load_twelve_months.py), and the queries see the same.

Local, no cost, about six minutes: `uv run pytest -m load tests/api/test_load_measures.py -s`.
"""

import asyncio
import time
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.deps import get_builder_enabled
from app.dashboards.measures import MEASURES
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _publish, _ran

pytestmark = pytest.mark.load

SCALE = 105
TEN_S, FIFTY_S = 2.0, 20.0
# One widget over twelve months, without and with a second split.
MONTHS_S, MONTHS_SPLIT_S = 1.0, 2.0
# Connections and subscriptions read every line of twelve agreements files. They measured 1.04 s and
# 2.11 s; the owner accepted that on 2026-12-25 and asked for the limits to follow.
FILES_S, FILES_SPLIT_S = 1.1, 2.2


def _columns(portal: Portal, table: str) -> list[str]:
    schema, name = table.split(".")
    rows = portal.query(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = :s AND table_name = :t AND column_name <> 'id'",
        s=schema,
        t=name,
    )
    return [r[0] for r in rows]


def _copy(portal: Portal, table: str, change: dict[str, str], source: str) -> None:
    """INSERT the rows of `source` (after FROM) into `table` with some columns changed."""
    columns = _columns(portal, table)
    chosen = ", ".join(change.get(c, f"t.{c}") for c in columns)
    into = f"{table} ({', '.join(columns)})"
    # Only names and expressions written in this file.
    portal.query(f"INSERT INTO {into} SELECT {chosen} FROM {source} RETURNING 1")  # noqa: S608


def _categories(portal: Portal, run_id: int) -> None:
    """Two devices in three fall in one of twenty categories users made (ADR 0016)."""
    portal.query(
        "INSERT INTO core.rule_category (key, name_el, name_en) "
        "SELECT 'c' || n, 'Κατηγορία ' || n, 'Category ' || n FROM generate_series(1, 20) n "
        "RETURNING 1"
    )
    portal.query(
        "UPDATE recon.device_result d SET category_id = c.id FROM core.rule_category c "
        "WHERE d.run_id = :r AND d.id % 3 <> 0 AND c.key = 'c' || (d.id % 20 + 1) RETURNING 1",
        r=run_id,
    )


def _distributors(portal: Portal, run_id: int) -> None:
    """Eleven devices in twelve have one of eleven distributors (ADR 0017)."""
    portal.query(
        "INSERT INTO core.distributor (name, name_key) "
        "SELECT 'Distributor ' || n, 'distributor ' || n FROM generate_series(1, 11) n RETURNING 1"
    )
    portal.query(
        "UPDATE recon.device_result d SET distributor_id = x.id FROM core.distributor x "
        "WHERE d.run_id = :r AND x.name = 'Distributor ' || (d.id % 12) RETURNING 1",
        r=run_id,
    )


def _twelve_months(portal: Portal, scale: int = SCALE, run_id: int | None = None) -> int:
    run_id = run_id or _ran(portal)
    _categories(portal, run_id)  # before the copies, which keep them
    _distributors(portal, run_id)
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    _copy(
        portal,
        "recon.device_result",
        {"device_key": "t.device_key || '-' || n"},
        f"recon.device_result t, generate_series(2, {scale}) n WHERE t.run_id = {run_id}",
    )
    for back in range(1, 12):
        month = f"(DATE '2026-11-01' - INTERVAL '{back} month')::date"
        _copy(portal, "core.period", {"period": month}, "core.period t WHERE period = '2026-11-01'")
        _copy(
            portal, "recon.recon_run", {"period": month}, f"recon.recon_run t WHERE id = {run_id}"
        )
        ((copy,),) = portal.query("SELECT max(id) FROM recon.recon_run")
        # A twentieth of the keys differ each month, so that devices are new, stuck and resolved.
        key = f"CASE WHEN t.id % 20 = {back} THEN t.device_key || '-m{back}' ELSE t.device_key END"
        _copy(
            portal,
            "recon.device_result",
            {"run_id": str(copy), "device_key": key},
            f"recon.device_result t WHERE t.run_id = {run_id}",
        )
    return run_id


def _widgets(n: int) -> list[dict[str, Any]]:
    """Every measure with every split it allows, the splits in turn, up to n of them."""
    splits: list[tuple[str, str | None]] = [(m.key, None) for m in MEASURES.values()]
    for i in range(max(len(m.breakdowns) for m in MEASURES.values())):
        splits += [(m.key, m.breakdowns[i]) for m in MEASURES.values() if i < len(m.breakdowns)]
    # Every seventh one, going round, so that ten widgets are a mix too.
    chosen = [splits[(i * 7) % len(splits)] for i in range(n)]
    return [
        {
            "id": f"w{i}",
            "type": "measure",
            "version": 1,
            "config": {"measure": m, **({"break_down_by": s} if s else {})},
        }
        for i, (m, s) in enumerate(chosen)
    ]


def test_dashboards_of_ten_and_fifty_measures_are_quick(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _twelve_months(portal)
    ((devices,),) = portal.query(
        "SELECT count(*) FROM recon.device_result WHERE run_id = :r AND on_invoice", r=run_id
    )
    assert devices > 17_000, devices
    spent: dict[int, float] = {}
    with portal.client("analyst") as c:
        for n in (10, 50):
            best = 1e9
            for _ in range(3):
                started = time.perf_counter()
                body = {"widgets": _widgets(n)}
                answer = c.post(f"/api/v1/runs/{run_id}/widget-data", json=body)
                best = min(best, time.perf_counter() - started)
                assert {r["status"] for r in answer.json()["results"]} == {"ok"}
            spent[n] = round(best, 2)
        slowest = []
        for w in _widgets(50):
            started = time.perf_counter()
            c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": [w]})
            slowest.append((round(time.perf_counter() - started, 3), str(w["config"])))
    print(devices, spent, sorted(slowest, reverse=True)[:8])  # noqa: T201 - the timings
    assert spent[10] < TEN_S, spent
    assert spent[50] < FIFTY_S, spent


FILE_ROWS = ("ax_agreement_line", "unit_snapshot_row", "td_invoice_line")
ROWS = ("recon.device_result", *(f"staging.{t}" for t in FILE_ROWS))


async def _statistics(db_url: str, *, gather: bool) -> None:
    """Keeps Postgres from gathering statistics by itself from now on; `gather`: once more, now.
    As the tables' owner; the app's own role may not."""
    engine = create_async_engine(db_url)
    async with engine.begin() as db:
        for table in ROWS:
            await db.execute(text(f"ALTER TABLE {table} SET (autovacuum_enabled = false)"))
            if gather:
                await db.execute(text(f"ANALYZE {table}"))
    await engine.dispose()


def test_a_widget_over_twelve_months_is_quick(portal: Portal, db_url: str) -> None:
    """Also before Postgres has gathered statistics on the new rows, as just after a run: then it
    took "2+ months" for a list of one device and compared every pair, 37 s for twelve months."""
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    asyncio.run(_statistics(db_url, gather=False))
    run_id = _twelve_months(portal)
    timed: dict[str, float] = {}
    with portal.client("analyst") as c:
        for m in MEASURES.values():
            if not m.by_month or m.unit in ("connection", "subscription"):
                continue  # those are counted from agreements files, below
            for split in (None, *m.breakdowns):
                config = {"measure": m.key, "months": 12}
                config |= {"break_down_by": split} if split else {}
                w = {"id": "w", "type": "measure", "version": 1, "config": config}
                best = 1e9
                for _ in range(2):
                    started = time.perf_counter()
                    answer = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": [w]})
                    best = min(best, time.perf_counter() - started)
                    (result,) = answer.json()["results"]
                    assert result["status"] == "ok", (config, result)
                    assert len(result["data"]["months"]) == 12
                timed[f"{m.key} by {split}"] = round(best, 2)
    slowest = sorted(timed.items(), key=lambda r: -r[1])
    print(slowest[:12])  # noqa: T201 - the timings
    assert max(t for k, t in timed.items() if k.endswith("by None")) < MONTHS_S, slowest[:12]
    assert max(timed.values()) < MONTHS_SPLIT_S, slowest[:12]


def _twelve_files(
    portal: Portal,
    run_id: int,
    lines: str,
    ids: str,
    scale: int,
    keys: tuple[str, ...],
    renamed: str,
) -> None:
    """A file for each of the twelve months at the real size. `ids`: the run's column of files."""
    ((november,),) = portal.query(
        f"SELECT {ids}[1] FROM recon.recon_run WHERE id = :r",  # noqa: S608
        r=run_id,
    )
    more = {k: f"t.{k} || '-' || n" for k in keys}
    source = f"{lines} t, generate_series(2, {scale}) n WHERE t.batch_id = {november}"
    _copy(portal, lines, more, source)
    for back in range(1, 12):
        month = f"(DATE '2026-11-01' - INTERVAL '{back} month')::date"
        change = {"period": month, "sha256": f"'{ids}-{back}'"}
        _copy(
            portal, "staging.import_batch", change, f"staging.import_batch t WHERE id = {november}"
        )
        ((copy,),) = portal.query("SELECT max(id) FROM staging.import_batch")
        # A twentieth of the lines differ each month, so that connections come and go.
        key = f"CASE WHEN t.id % 20 = {back} THEN t.{renamed} || '-m{back}' ELSE t.{renamed} END"
        source = f"{lines} t WHERE t.batch_id = {november}"
        _copy(portal, lines, {"batch_id": str(copy), renamed: key}, source)
        portal.query(
            f"UPDATE recon.recon_run SET {ids} = ARRAY[{copy}]::bigint[] "  # noqa: S608
            f"WHERE period = {month} RETURNING 1"
        )


def _twelve_agreement_files(portal: Portal, run_id: int) -> None:
    keys = ("agreement", "job_number", "device_key", "billing_customer_code")
    lines = "staging.ax_agreement_line"
    _twelve_files(portal, run_id, lines, "ax_batch_ids", 133, keys, "job_number")


OVER: dict[str, Any] = {"months": 12, "years": 2, "change": "previous"}
FALLS: dict[str, Any] = {**OVER, "sort": "change_asc", "limit": 50}


def _growth_times(
    portal: Portal, run_id: int, asked: list[tuple[str, str | None, dict[str, Any]]]
) -> dict[str, float]:
    timed: dict[str, float] = {}
    with portal.client("analyst") as c:
        for measure, split, more in asked:
            config = {"measure": measure, **({"break_down_by": split} if split else {}), **more}
            w = {"id": "w", "type": "measure", "version": 1, "config": config}
            best = 1e9
            for _ in range(2):
                started = time.perf_counter()
                answer = c.post(f"/api/v1/runs/{run_id}/widget-data", json={"widgets": [w]})
                best = min(best, time.perf_counter() - started)
                (result,) = answer.json()["results"]
                assert result["status"] == "ok", (config, result)
            if more:
                assert len(result["data"]["months"]) == 14  # the months, 2025 and 2026
            timed[f"{measure} by {split} {'over time' if more else ''}"] = round(best, 2)
    print(timed)  # noqa: T201 - the timings
    return timed


def _is_quick(
    timed: dict[str, float], whole: float = MONTHS_S, split: float = MONTHS_SPLIT_S
) -> None:
    assert max(t for k, t in timed.items() if "by None" in k) < whole, timed
    assert max(timed.values()) < split, timed


def test_growth_of_connections_over_twelve_months_is_quick(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _twelve_months(portal, scale=1)  # no device is read
    _twelve_agreement_files(portal, run_id)
    ((lines,),) = portal.query("SELECT count(*) FROM staging.ax_agreement_line")
    assert lines > 12 * 30_000, lines
    asked: list[tuple[str, str | None, dict[str, Any]]] = [
        ("connections", None, OVER),
        ("connections", "product", OVER),
        ("connections", "business_line", OVER),
        ("subscriptions", "product", OVER),
        ("connections", "product", {}),
        ("connections", "customer", OVER),
        ("connections", "ax.service_start.year", OVER),
        ("connections", "ax.network_provider", {**OVER, "filters": {"product": "SFM"}}),
    ]
    _is_quick(_growth_times(portal, run_id, asked), FILES_S, FILES_SPLIT_S)


def test_growth_of_devices_over_twelve_months_is_quick(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _twelve_months(portal)
    asked: list[tuple[str, str | None, dict[str, Any]]] = [
        ("td_devices", None, OVER),
        ("td_devices", "product", OVER),
        ("unexplained", "customer", FALLS),
        ("stuck_unexplained", "service", OVER),
    ]
    _is_quick(_growth_times(portal, run_id, asked))


def test_devices_by_category_over_twelve_months_are_quick(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _twelve_months(portal)
    in_one = {"filters": {"category": "c5"}}
    ((devices, placed),) = portal.query(
        "SELECT count(*), count(category_id) FROM recon.device_result WHERE run_id = :r", r=run_id
    )
    assert placed > devices / 2, (devices, placed)
    asked: list[tuple[str, str | None, dict[str, Any]]] = [
        ("devices", "category", {}),
        ("devices", "category", OVER),
        ("td_devices", "category", OVER),
        ("ax_only", "category", FALLS),
        ("td_devices", None, {**OVER, **in_one}),
        ("td_devices", "customer", {**OVER, **in_one}),
    ]
    _is_quick(_growth_times(portal, run_id, asked))


def test_devices_by_distributor_over_twelve_months_are_quick(portal: Portal) -> None:
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _twelve_months(portal)
    ((devices, placed),) = portal.query(
        "SELECT count(*), count(distributor_id) FROM recon.device_result WHERE run_id = :r",
        r=run_id,
    )
    assert placed > devices / 2, (devices, placed)
    ((one,),) = portal.query("SELECT id::text FROM core.distributor WHERE name = 'Distributor 5'")
    in_one = {"filters": {"distributor": one}}
    asked: list[tuple[str, str | None, dict[str, Any]]] = [
        ("devices", "distributor", {}),
        ("devices", "distributor", OVER),
        ("td_devices", "distributor", OVER),
        ("ax_only", "distributor", FALLS),
        ("td_devices", None, {**OVER, **in_one}),
        ("td_devices", "customer", {**OVER, **in_one}),
    ]
    _is_quick(_growth_times(portal, run_id, asked))


def test_devices_by_a_column_of_the_files_are_quick(portal: Portal, db_url: str) -> None:
    """Each month's devices are matched with the 25,000 to 32,000 rows of its own files. Postgres
    has statistics on one month only, as just after a run: for a month it does not know it expects
    one row, and it then compared every device with every row, over 9 s for each widget."""
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    run_id = _ran(portal)
    asyncio.run(_statistics(db_url, gather=True))
    run_id = _twelve_months(portal, run_id=run_id)
    _twelve_agreement_files(portal, run_id)
    unit, invoice = "staging.unit_snapshot_row", "staging.td_invoice_line"
    _twelve_files(portal, run_id, unit, "unit_batch_ids", 132, ("device_key",), "unit_name")
    _twelve_files(portal, run_id, invoice, "td_batch_ids", 105, ("device_key",), "unit_name")
    cosmote = {"filters": {"ax.network_provider": "COSMOTE"}}
    asked: list[tuple[str, str | None, dict[str, Any]]] = [
        ("td_devices", "ax.network_provider", OVER),
        ("td_devices", "unit.make", OVER),
        ("unexplained", "unit.created_date.month", FALLS),
        ("td_devices", "invoice.service_start.year", OVER),
        ("td_devices", None, {**OVER, **cosmote}),
        ("td_devices", "unit.unit_model", {}),
    ]
    _is_quick(_growth_times(portal, run_id, asked))
