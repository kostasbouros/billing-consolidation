"""Load test (ADR 0012): dashboards of measures on twelve months at the real files' size.

The fixture month's result rows are copied in the database SCALE times with a suffix on each key,
then the whole month is copied to the eleven before it: about 18,000 invoice devices a month.
Faster than importing twelve months (test_load_twelve_months.py), and the queries see the same.

Local, no cost, about a minute: `uv run pytest -m load tests/api/test_load_measures.py -s`.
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


def _twelve_months(portal: Portal) -> int:
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    _copy(
        portal,
        "recon.device_result",
        {"device_key": "t.device_key || '-' || n"},
        f"recon.device_result t, generate_series(2, {SCALE}) n WHERE t.run_id = {run_id}",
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
    for i in range(8):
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


async def _without_statistics(db_url: str) -> None:
    """As the tables' owner; the app's own role may not."""
    engine = create_async_engine(db_url)
    async with engine.begin() as db:
        await db.execute(text("ALTER TABLE recon.device_result SET (autovacuum_enabled = false)"))
    await engine.dispose()


def test_a_widget_over_twelve_months_is_quick(portal: Portal, db_url: str) -> None:
    """Also before Postgres has gathered statistics on the new rows, as just after a run: then it
    took "2+ months" for a list of one device and compared every pair, 37 s for twelve months."""
    portal.app.dependency_overrides[get_builder_enabled] = lambda: True
    asyncio.run(_without_statistics(db_url))
    run_id = _twelve_months(portal)
    timed: dict[str, float] = {}
    with portal.client("analyst") as c:
        for m in MEASURES.values():
            if not m.by_month:
                continue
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
