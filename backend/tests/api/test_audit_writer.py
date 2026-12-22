"""audit.record writes inside the caller's transaction (phase-5 spec)."""

import asyncio
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.audit import record
from app.db.models import AuditLog


def rows(db_url: str, work: Any) -> list[AuditLog]:
    async def go() -> list[AuditLog]:
        engine = create_async_engine(db_url)
        sm = async_sessionmaker(engine, expire_on_commit=False)
        try:
            try:
                async with sm.begin() as db:
                    await work(db)
            except RuntimeError:
                pass
            async with sm() as db:
                return list((await db.scalars(select(AuditLog).order_by(AuditLog.id))).all())
        finally:
            await engine.dispose()

    return asyncio.run(go())


def test_record_stores_one_row_with_only_allowed_fields(db_url: str) -> None:
    when = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)

    async def work(db: Any) -> None:
        await record(
            db,
            actor_id=None,
            action="user.update",
            entity="user",
            entity_id=5,
            before={"email": "a@example.com", "password_hash": "$argon2id$x", "is_active": True},
            after={"email": "b@example.com", "totp_secret_enc": "gAAAA", "last_login_at": when},
            ip="203.0.113.7",
            user_agent="pytest",
        )

    (row,) = rows(db_url, work)
    assert row.action == "user.update"
    assert (row.entity, row.entity_id) == ("user", "5")
    assert row.before == {"email": "a@example.com", "is_active": True}
    assert row.after == {"email": "b@example.com", "last_login_at": "2026-12-21T09:00:00+00:00"}
    assert str(row.ip) == "203.0.113.7"
    assert row.user_agent == "pytest"


def test_a_rolled_back_change_leaves_no_row(db_url: str) -> None:
    async def work(db: Any) -> None:
        await record(db, actor_id=None, action="user.create", entity="user", entity_id=1)
        raise RuntimeError("the change failed after the audit call")

    assert rows(db_url, work) == []


def test_an_unknown_entity_is_refused_and_writes_nothing(db_url: str) -> None:
    async def work(db: Any) -> None:
        with pytest.raises(KeyError):
            await record(db, actor_id=None, action="x", entity="customer", after={"name": "n"})

    assert rows(db_url, work) == []


def test_an_address_that_is_not_an_ip_is_stored_as_none_and_a_long_agent_is_cut(
    db_url: str,
) -> None:
    async def work(db: Any) -> None:
        await record(
            db,
            actor_id=None,
            action="user.create",
            entity="user",
            ip="testclient",
            user_agent="x" * 2000,
        )

    (row,) = rows(db_url, work)
    assert row.ip is None
    assert row.user_agent == "x" * 500
