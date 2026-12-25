"""One widget that fails must not take the others down (widget-data, status 'error').

Hand values: tests/fixtures/EXPECTED.md (22 unexplained, 157 counted devices on the invoice).
"""

import logging
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_sm
from app.api.v1 import widgets as endpoint
from app.db import results
from app.db.engine import APP_ROLE, connect_args
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _ran
from tests.api.test_widget_data_api import _data, _kpi

CUSTOMER = "542655552"
MATRIX = {
    "id": "bad",
    "type": "unexplained_matrix",
    "version": 1,
    "config": {"filters": {"customer": CUSTOMER}},
}


@pytest.fixture
def run_id(portal: Portal) -> int:
    return _ran(portal)


def _break(monkeypatch: pytest.MonkeyPatch, sql: str) -> None:
    async def broken(db: AsyncSession, *_: Any) -> list[Any]:
        await db.execute(text(sql), {"customer": CUSTOMER} if ":customer" in sql else {})
        return []

    monkeypatch.setattr(results, "unexplained_matrix", broken)


def test_a_failed_query_leaves_the_widgets_around_it_right(
    portal: Portal, run_id: int, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _break(monkeypatch, "SELECT CAST(:customer AS text) FROM no_such_table")
    with caplog.at_level(logging.INFO), portal.client("analyst") as c:
        before, bad, after = _data(c, run_id, _kpi("unexplained"), MATRIX, _kpi("td_devices"))
    assert (before["status"], before["data"]["value"]) == ("ok", 22)
    assert bad == {"id": "bad", "status": "error", "data": None, "error": "query_failed"}
    assert (after["status"], after["data"]["value"]) == ("ok", 157)
    (line,) = [r.getMessage() for r in caplog.records if r.name == "app.widgets"]
    assert "unexplained_matrix" in line
    assert "query_failed" in line
    assert CUSTOMER not in caplog.text


def test_a_query_past_its_time_limit_leaves_the_widgets_around_it_right(
    portal: Portal, run_id: int, db_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The app's own per-query limit (command_timeout), shortened so that the test is quick.
    limited = async_sessionmaker(
        create_async_engine(
            db_url, poolclass=NullPool, connect_args=connect_args(APP_ROLE, timeout_s=2.0)
        ),
        expire_on_commit=False,
    )
    _break(monkeypatch, "SELECT pg_sleep(30)")
    with portal.client("analyst") as c:
        portal.app.dependency_overrides[get_sm] = lambda: limited
        before, bad, after = _data(c, run_id, _kpi("unexplained"), MATRIX, _kpi("td_devices"))
    assert (before["status"], before["data"]["value"]) == ("ok", 22)
    assert bad == {"id": "bad", "status": "error", "data": None, "error": "timeout"}
    assert (after["status"], after["data"]["value"]) == ("ok", 157)


def test_widgets_past_the_requests_time_budget_are_not_started(
    portal: Portal, run_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Start, first widget's check, second widget's check: the budget has just run out.
    ticks = iter([0.0, endpoint.BUDGET_S - 0.1, endpoint.BUDGET_S])
    monkeypatch.setattr(endpoint, "_clock", lambda: next(ticks))
    with portal.client("analyst") as c:
        first, late = _data(c, run_id, _kpi("unexplained"), _kpi("td_devices"))
    assert (first["status"], first["data"]["value"]) == ("ok", 22)
    assert (late["status"], late["data"], late["error"]) == ("error", None, "time_budget")
