import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from tests.api.conftest import alembic_config


async def _tables(url: str) -> set[str]:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'core'")
        )
        names = {r[0] for r in rows}
    await engine.dispose()
    return names


def test_migrations_go_up_down_and_up_again_on_an_empty_database(empty_db_url: str) -> None:
    cfg = alembic_config(empty_db_url)

    command.upgrade(cfg, "head")
    assert {"app_user", "role", "permission", "role_permission", "user_role", "user_session"} <= (
        asyncio.run(_tables(empty_db_url))
    )

    command.downgrade(cfg, "base")
    assert asyncio.run(_tables(empty_db_url)) == set()

    command.upgrade(cfg, "head")
    assert "app_user" in asyncio.run(_tables(empty_db_url))
