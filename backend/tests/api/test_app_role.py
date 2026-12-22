"""The app's database role (phase-5 spec): INSERT and SELECT on audit.audit_log only, so
Postgres itself refuses to change or remove an audit row. Migrations run as the owner."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.db.engine import APP_ROLE, connect_args


def as_app(db_url: str, work: Callable[[AsyncConnection], Awaitable[Any]]) -> Any:
    async def go() -> Any:
        engine = create_async_engine(db_url, connect_args=connect_args(APP_ROLE))
        try:
            async with engine.begin() as conn:
                return await work(conn)
        finally:
            await engine.dispose()

    return asyncio.run(go())


def insert_row(conn: AsyncConnection) -> Awaitable[Any]:
    return conn.execute(
        text("INSERT INTO audit.audit_log (action, entity) VALUES ('x.test', 'user')")
    )


def test_the_app_connects_as_its_role(db_url: str) -> None:
    async def who(conn: AsyncConnection) -> Any:
        return (await conn.execute(text("SELECT current_user"))).scalar()

    assert as_app(db_url, who) == "portal_app"


def test_the_app_role_may_add_and_read_audit_rows(db_url: str) -> None:
    async def work(conn: AsyncConnection) -> Any:
        await insert_row(conn)
        return (await conn.execute(text("SELECT count(*) FROM audit.audit_log"))).scalar()

    assert as_app(db_url, work) == 1


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit.audit_log SET action = 'changed'",
        "DELETE FROM audit.audit_log",
        "TRUNCATE audit.audit_log",
    ],
)
def test_the_app_role_cannot_change_or_remove_audit_rows(db_url: str, sql: str) -> None:
    async def work(conn: AsyncConnection) -> None:
        await insert_row(conn)
        await conn.execute(text(sql))

    with pytest.raises(DBAPIError, match="permission denied"):
        as_app(db_url, work)


def test_the_app_role_may_change_the_other_tables(db_url: str) -> None:
    async def work(conn: AsyncConnection) -> Any:
        await conn.execute(text("INSERT INTO core.period (period) VALUES ('2026-11-01')"))
        await conn.execute(text("UPDATE core.period SET status = 'locked'"))
        await conn.execute(text("DELETE FROM core.period"))
        return (await conn.execute(text("SELECT count(*) FROM core.period"))).scalar()

    assert as_app(db_url, work) == 0
