"""Reporting views for Power BI (Phase 10 spec): published months only, through a role that
reads the reporting schema and nothing else."""

import asyncio
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.engine import connect_args
from tests.api.portal import Portal
from tests.api.test_own_categories_api import GROUP, _own, _save
from tests.api.test_publish_lock_api import _ran
from tests.api.test_retention import _published_month

ROLE = "portal_reporting"


def _as_reporting(db_url: str, sql: str) -> list[Any]:
    async def go() -> list[Any]:
        engine = create_async_engine(db_url, connect_args=connect_args(ROLE))
        try:
            async with engine.connect() as conn:
                return [tuple(r) for r in await conn.execute(text(sql))]
        finally:
            await engine.dispose()

    return asyncio.run(go())


def test_the_views_show_a_published_month(portal: Portal, db_url: str) -> None:
    _published_month(portal)

    kpi = _as_reporting(db_url, "SELECT period, td_units, matched FROM reporting.period_kpi")
    devices = _as_reporting(db_url, "SELECT count(*) FROM reporting.device_month")
    customers = _as_reporting(db_url, "SELECT count(*) FROM reporting.customer_month")
    cases = _as_reporting(db_url, "SELECT count(*) FROM reporting.review_case")

    assert [(str(p), td, m) for p, td, m in kpi] == [("2026-11-01", 157, 97)]  # EXPECTED.md
    assert devices[0][0] == portal.query("SELECT count(*) FROM recon.device_result")[0][0]
    assert customers[0][0] == portal.query("SELECT count(*) FROM recon.customer_result")[0][0]
    assert cases[0][0] == portal.query("SELECT count(*) FROM core.review_case")[0][0]


def test_an_unpublished_run_is_not_reported(portal: Portal, db_url: str) -> None:
    _ran(portal)
    assert _as_reporting(db_url, "SELECT count(*) FROM reporting.device_month") == [(0,)]
    assert _as_reporting(db_url, "SELECT count(*) FROM reporting.customer_month") == [(0,)]


def test_the_device_view_leaves_out_the_columns_that_name_people(db_url: str) -> None:
    columns = {
        r[0]
        for r in _as_reporting(
            db_url,
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'reporting' AND table_name = 'device_month'",
        )
    }
    assert columns  # the view exists and the role can see it
    named = {"td_unit_name", "td_company", "sim", "ax_vehicle", "ax_billing_customer_name"}
    assert columns.isdisjoint(named)


APP_TABLES = [
    "recon.device_result",
    "staging.ax_agreement_line",
    "core.app_user",
    "audit.audit_log",
]


@pytest.mark.parametrize("table", APP_TABLES)
def test_the_role_cannot_read_the_app_tables(db_url: str, table: str) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        _as_reporting(db_url, f"SELECT 1 FROM {table} LIMIT 1")  # noqa: S608 - fixed names


def _columns(db_url: str, view: str) -> list[str]:
    sql = (
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'reporting' ORDER BY table_name, ordinal_position"
    )
    return [column for name, column in _as_reporting(db_url, sql) if name == view]


def test_power_bi_reads_the_own_categories(portal: Portal, db_url: str) -> None:
    with portal.client("billing_manager") as c:
        assert _save(c, [GROUP], [_own()]).status_code == 201
    _published_month(portal)

    named = _as_reporting(
        db_url,
        "SELECT c.name_el, c.name_en, count(*) FROM reporting.device_month d "
        "JOIN reporting.rule_category c ON c.id = d.category_id GROUP BY c.name_el, c.name_en",
    )
    moved = _as_reporting(db_url, "SELECT sum(own_category) FROM reporting.customer_month")

    assert named == [("Όμιλος", "Group", 44)]  # EXPECTED.md, "Own categories"
    assert moved == [(10,)]
    # New columns come last, so a report made before keeps working.
    assert _columns(db_url, "device_month")[-3:-1] == ["created_date", "category_id"]
    assert _columns(db_url, "customer_month")[-2:] == ["flag", "own_category"]
    assert _columns(db_url, "rule_category") == ["id", "name_el", "name_en"]
