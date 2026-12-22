from functools import lru_cache
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.config import get_settings


# Made by migration 0009: may read and write the app's tables, but only add and read audit
# rows. The login user (who owns the tables and runs migrations) switches to it on connect.
APP_ROLE = "portal_app"


def connect_args(role: str | None, timeout_s: float | None = None) -> dict[str, Any]:
    args: dict[str, Any] = {}
    if timeout_s is not None:
        args["timeout"] = args["command_timeout"] = timeout_s
    if role:
        # A startup parameter, so every pooled connection is the role from its first query.
        args["server_settings"] = {"role": role}
    return args


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        connect_args=connect_args(settings.database_role, settings.db_connect_timeout_s),
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker:  # type: ignore[type-arg]
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def ping_database() -> None:
    async with get_engine().connect() as conn:
        await conn.execute(text("SELECT 1"))
