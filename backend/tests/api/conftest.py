"""Database tier: each test gets its own fresh, migrated Postgres database.

Needs a running Postgres (docker compose up -d postgres). The server is taken from
TEST_DATABASE_URL, or the local compose defaults.
"""

import asyncio
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command

if TYPE_CHECKING:
    from tests.api.portal import Portal

SERVER_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://portal:portal@127.0.0.1:5432/portal"
)
BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))


async def _admin(sql: str) -> None:
    engine = create_async_engine(SERVER_URL, isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        await conn.execute(text(sql))
    await engine.dispose()


def alembic_config(url: str) -> Config:
    cfg = Config(os.path.join(BACKEND, "alembic.ini"))
    cfg.attributes["database_url"] = url
    return cfg


@contextmanager
def _database(template: str = "template1") -> Iterator[str]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    asyncio.run(_admin(f'CREATE DATABASE "{name}" TEMPLATE "{template}"'))
    try:
        yield name
    finally:
        asyncio.run(_admin(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def _url(name: str) -> str:
    return make_url(SERVER_URL).set(database=name).render_as_string(hide_password=False)


@pytest.fixture
def empty_db_url() -> Iterator[str]:
    with _database() as name:
        yield _url(name)


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    """A database with every migration applied, which db_url copies and no test may open."""
    with _database() as name:
        command.upgrade(alembic_config(_url(name)), "head")
        yield name


@pytest.fixture(scope="session")
def seeded_db(migrated_db: str) -> Iterator[str]:
    """A migrated database with the seed and one user per role, which a test with portal copies
    and no test may open. Seeding took half of a short test's time when each test did its own."""
    from tests.api.portal import seed_portal

    with _database(migrated_db) as name:
        asyncio.run(seed_portal(_url(name)))
        yield name


@pytest.fixture
def db_url(request: pytest.FixtureRequest) -> Iterator[str]:
    """The test's own database: empty tables, or the seeded ones if the test uses portal."""
    template = "seeded_db" if "portal" in request.fixturenames else "migrated_db"
    with _database(request.getfixturevalue(template)) as name:
        yield _url(name)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        item.add_marker(pytest.mark.db)


@pytest.fixture
def portal(db_url: str, tmp_path: Path) -> "Portal":
    from tests.api.portal import Portal

    return Portal(db_url, tmp_path / "uploads")
