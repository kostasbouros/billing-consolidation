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
from app.imports.profiles import PROFILES, profile_to_json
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
        "distributor",
        "rule_set",
        "rule",
        "rule_category",
        "rule_set_category",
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


async def _sql(url: str, *statements: str, **params: Any) -> list[Any]:
    """Run the statements; the rows of the last one if it returns any."""
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        for statement in statements:
            result = await conn.execute(text(statement), params)
        rows = [tuple(r) for r in result] if result.returns_rows else []
    await engine.dispose()
    return rows


def _definitions(url: str) -> dict[str, Any]:
    query = "SELECT source_type, definition FROM core.import_profile"
    return dict(asyncio.run(_sql(url, query)))


def test_stored_import_profiles_learn_which_columns_are_required(empty_db_url: str) -> None:
    """A database seeded before 0017 ends with the profiles the code has now."""
    cfg = alembic_config(empty_db_url)
    command.upgrade(cfg, "head")
    now = {p.source: profile_to_json(p) for p in PROFILES}
    for source, definition in now.items():
        insert = (
            "INSERT INTO core.import_profile (source_type, definition)"
            " VALUES (:s, CAST(:d AS jsonb))"
        )
        asyncio.run(_sql(empty_db_url, insert, s=source, d=json.dumps(definition)))
    command.downgrade(cfg, "0016")
    old = _definitions(empty_db_url)
    assert all("either" not in d for d in old.values())
    assert all("required" not in c for d in old.values() for c in d["columns"])
    command.upgrade(cfg, "head")
    assert _definitions(empty_db_url) == now


def test_undoing_0017_keeps_a_case_whose_month_was_deleted(empty_db_url: str) -> None:
    cfg = alembic_config(empty_db_url)
    command.upgrade(cfg, "head")
    asyncio.run(
        _sql(
            empty_db_url,
            "INSERT INTO core.review_case (subject_type, subject_key, opened_in_period)"
            " VALUES ('device', 'D1', '2026-11-01')",
            "INSERT INTO core.review_case_period (case_id, period, run_id, outcome)"
            " SELECT id, '2026-11-01', NULL, 'unexplained' FROM core.review_case",
        )
    )
    command.downgrade(cfg, "0016")
    assert asyncio.run(_sql(empty_db_url, "SELECT subject_key FROM core.review_case")) == [("D1",)]
    assert asyncio.run(_sql(empty_db_url, "SELECT CAST(period AS text) FROM core.period")) == [
        ("2026-11-01",)
    ]
    assert asyncio.run(_sql(empty_db_url, "SELECT count(*) FROM core.review_case_period")) == [(0,)]
    command.upgrade(cfg, "head")
