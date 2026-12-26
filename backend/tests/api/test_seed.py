"""The seed: roles and permissions (plan 6.5), rules, import profiles and settings.

Expected grants are written out here by hand from the Phase 3 and Phase 4 specs,
not read from the code.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db.reference import load_profiles, load_rule_set
from app.db.seed import seed
from app.imports.profiles import PROFILES
from app.recon.rules import DEFAULT_RULES_DIR, load_rule_files

SEEDED = (
    "core.permission",
    "core.role",
    "core.role_permission",
    "core.rule_set",
    "core.rule",
    "core.import_profile",
    "core.setting",
    "core.dashboard",
)


def _with_db[T](url: str, work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    async def run() -> T:
        engine = create_async_engine(url)
        try:
            sm = async_sessionmaker(engine)
            await seed(sm, None, None)
            async with sm() as db:
                return await work(db)
        finally:
            await engine.dispose()

    return asyncio.run(run())


async def _snapshot(db: AsyncSession) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {}
    for table in SEEDED:
        rows = await db.execute(text(f"SELECT * FROM {table} ORDER BY 1, 2"))  # noqa: S608
        out[table] = [tuple(r) for r in rows]
    return out


def test_seeding_twice_changes_nothing(db_url: str) -> None:
    first = _with_db(db_url, _snapshot)
    second = _with_db(db_url, _snapshot)  # seeds again before reading
    assert second == first
    assert all(first[t] for t in SEEDED)


async def _grants(db: AsyncSession) -> dict[str, set[str]]:
    rows = await db.execute(
        text(
            "SELECT r.code, p.code FROM core.role r "
            "LEFT JOIN core.role_permission rp ON rp.role_id = r.id "
            "LEFT JOIN core.permission p ON p.id = rp.permission_id"
        )
    )
    grants: dict[str, set[str]] = {}
    for role, perm in rows:
        grants.setdefault(role, set())
        if perm is not None:
            grants[role].add(perm)
    return grants


def test_roles_get_the_phase_7_permissions_of_plan_6_5(db_url: str) -> None:
    grants = _with_db(db_url, _grants)
    assert grants["billing_manager"] == {
        "periods:read",
        "periods:create",
        "periods:lock",
        "periods:delete",
        "imports:read",
        "imports:create",
        "imports:confirm",
        "imports:delete",
        "imports:download",
        "distributors:edit",  # ADR 0017
        "profiles:read",
        "jobs:read",
        "runs:read",
        "runs:create",
        "runs:publish",
        "exports:create",
        "lists:export",
        "roles:read",
        "settings:read",
        "dashboards:read",
        "dashboards:create",
        "dashboards:share",
        # Plan 6.5: edits rules and mappings, works cases.
        "cases:read",
        "cases:work",
        "rules:read",
        "rules:edit",
        "mappings:read",
        "mappings:edit",
    }
    assert grants["analyst"] == {
        "periods:read",
        "imports:read",
        "imports:create",
        "profiles:read",
        "jobs:read",
        "runs:read",
        "runs:create",
        "exports:create",
        "lists:export",
        "dashboards:read",
        "dashboards:create",
        "dashboards:share",
        # Plan 6.5: works cases and edits mappings; reads rules but does not edit them.
        "cases:read",
        "cases:work",
        "rules:read",
        "mappings:read",
        "mappings:edit",
    }
    assert grants["viewer"] == {
        "periods:read",
        "runs:read",
        "dashboards:read",
        "dashboards:create",
        "dashboards:share",
    }
    assert grants["operations"] == grants["viewer"] | {"lists:export"}
    assert grants["auditor"] == {
        "periods:read",
        "imports:read",
        "profiles:read",
        "jobs:read",
        "runs:read",
        "roles:read",
        "audit:read",
        "dashboards:read",
        "cases:read",
        "rules:read",
        "mappings:read",
    }
    assert grants["administrator"] == grants["billing_manager"] | {
        "users:manage",
        "periods:unlock",
        "settings:edit",
        "texts:edit",
        "audit:read",
        "dashboards:edit_default",
    }


def test_the_rules_in_the_database_equal_the_rule_files(db_url: str) -> None:
    async def work(db: AsyncSession) -> Any:
        return await load_rule_set(db)

    rule_set_id, rules = _with_db(db_url, work)
    assert rule_set_id > 0
    assert rules == load_rule_files(DEFAULT_RULES_DIR)


@pytest.mark.parametrize("profile", PROFILES, ids=lambda p: p.source)
def test_each_stored_profile_equals_the_one_in_code(db_url: str, profile: Any) -> None:
    async def work(db: AsyncSession) -> Any:
        return await load_profiles(db)

    assert _with_db(db_url, work)[profile.source] == profile


def test_settings_have_their_defaults(db_url: str) -> None:
    async def work(db: AsyncSession) -> dict[str, Any]:
        rows = await db.execute(text("SELECT key, value FROM core.setting"))
        return {key: value for key, value in rows}

    assert _with_db(db_url, work) == {
        "silent_unit_days": 90,
        "upload_max_mb": 50,
        "overdue_grace_days": 0,
        "match_pct_alert": 0,
        "lockout_max_email_failures": 5,
        "lockout_max_ip_failures": 20,
        "lockout_window_minutes": 15,
        "session_ttl_minutes": 480,
        "retention_months": 24,
    }


def test_a_role_with_no_permissions_still_exists(db_url: str) -> None:
    # Guard against the LEFT JOIN above hiding a role: every one of the six is there.
    async def work(db: AsyncSession) -> set[str]:
        return set((await db.scalars(select(text("code")).select_from(text("core.role")))).all())

    assert _with_db(db_url, work) == {
        "administrator",
        "billing_manager",
        "analyst",
        "viewer",
        "operations",
        "auditor",
    }


def test_the_default_dashboard_is_seeded_once_with_the_plan_layout(db_url: str) -> None:
    from app.dashboards.catalogue import DEFAULT_LAYOUT

    async def work(db: AsyncSession) -> list[Any]:
        rows = await db.execute(
            text(
                "SELECT owner_id, layout, is_default_copy FROM core.dashboard "
                "WHERE is_system_default"
            )
        )
        return list(rows)

    _with_db(db_url, work)  # each call seeds, so this is the second seed
    rows = _with_db(db_url, work)
    assert len(rows) == 1
    owner_id, layout, is_copy = rows[0]
    assert owner_id is None
    assert is_copy is False
    assert layout == DEFAULT_LAYOUT
