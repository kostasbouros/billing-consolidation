import asyncio
import json
from typing import Any

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from app.dashboards.catalogue import DEFAULT_LAYOUT
from app.db.models import Base
from tests.api.conftest import alembic_config

# Plan section 4, plus core.job and core.idempotency_key (Phase 3 spec). Grows per migration.
EXPECTED: dict[str, set[str]] = {
    "core": {
        "app_user",
        "role",
        "permission",
        "role_permission",
        "user_role",
        "user_session",
        "period",
        "customer",
        "customer_alias",
        "rule_set",
        "rule",
        "import_match",
        "import_profile",
        "invoice_region",
        "setting",
        "login_attempt",
        "review_case",
        "case_note",
        "review_case_period",
        "case_event",
        "device_mark",
        "device_mark_batch",
        "dashboard",
        "dashboard_share",
        "job",
        "idempotency_key",
        "password_reset_token",
        "recovery_code",
        "ui_language",
        "ui_text",
    },
    "staging": {
        "import_batch",
        "import_issue",
        "td_invoice_line",
        "ax_agreement_line",
        "unit_snapshot_row",
    },
    "recon": {
        "recon_run",
        "device_result",
        "customer_result",
        "active_unit_finding",
        "billing_overdue_line",
        "period_kpi",
    },
    "audit": {"audit_log"},
}


async def _tables(url: str) -> dict[str, set[str]]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT table_schema, table_name FROM information_schema.tables "
                "WHERE table_schema IN ('core', 'staging', 'recon', 'audit')"
            )
        )
        found: dict[str, set[str]] = {}
        for schema, name in rows:
            found.setdefault(schema, set()).add(name)
    await engine.dispose()
    return found


def test_migrations_go_up_down_and_up_again_on_an_empty_database(empty_db_url: str) -> None:
    cfg = alembic_config(empty_db_url)

    command.upgrade(cfg, "head")
    assert asyncio.run(_tables(empty_db_url)) == EXPECTED

    command.downgrade(cfg, "base")
    assert asyncio.run(_tables(empty_db_url)) == {}

    command.upgrade(cfg, "head")
    assert asyncio.run(_tables(empty_db_url)) == EXPECTED


def _diff(conn: Connection) -> list[Any]:
    ctx = MigrationContext.configure(
        conn,
        opts={
            "include_schemas": True,
            "include_name": lambda name, type_, _: (
                not (type_ == "table" and name == "alembic_version")
            ),
        },
    )
    return list(compare_metadata(ctx, Base.metadata))


async def _model_diff(url: str) -> list[Any]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        diff = await conn.run_sync(_diff)
    await engine.dispose()
    return diff


def test_models_match_the_migrated_schema(db_url: str) -> None:
    assert asyncio.run(_model_diff(db_url)) == []


async def _default_layout(url: str, new: dict[str, Any] | None = None) -> dict[str, Any]:
    """The system default's layout, after storing `new` as it."""
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        if new is not None:
            await conn.execute(text("DELETE FROM core.dashboard WHERE is_system_default"))
            await conn.execute(
                text(
                    "INSERT INTO core.dashboard (name, is_system_default, layout) "
                    "VALUES ('Default', true, CAST(:layout AS jsonb))"
                ),
                {"layout": json.dumps(new)},
            )
        row = await conn.scalar(text("SELECT layout FROM core.dashboard WHERE is_system_default"))
    await engine.dispose()
    assert isinstance(row, dict)
    return row


def test_a_seeded_default_dashboard_gets_the_taller_layout(empty_db_url: str) -> None:
    cfg = alembic_config(empty_db_url)
    command.upgrade(cfg, "head")
    asyncio.run(_default_layout(empty_db_url, DEFAULT_LAYOUT))

    command.downgrade(cfg, "0012")
    before = asyncio.run(_default_layout(empty_db_url))
    assert [w["h"] for w in before["widgets"]] == [2] * 6 + [3, 5, 5, 4, 4]

    command.upgrade(cfg, "head")
    assert asyncio.run(_default_layout(empty_db_url)) == DEFAULT_LAYOUT


def test_a_default_dashboard_an_administrator_changed_is_left_alone(empty_db_url: str) -> None:
    cfg = alembic_config(empty_db_url)
    command.upgrade(cfg, "0012")
    edited = {"widgets": DEFAULT_LAYOUT["widgets"][:2]}
    asyncio.run(_default_layout(empty_db_url, edited))

    command.upgrade(cfg, "head")
    assert asyncio.run(_default_layout(empty_db_url)) == edited
