import asyncio

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app.config import get_settings
from app.db.models import Base

SCHEMAS = ("core", "staging", "recon", "audit")
target_metadata = Base.metadata


def _url() -> str:
    # Tests pass their own database URL; otherwise it comes from the environment.
    url = context.config.attributes.get("database_url")
    return str(url) if url else get_settings().database_url.get_secret_value()


def _include_name(name: str | None, type_: str, parent_names: object) -> bool:
    # Alembic's own version table is not part of the model.
    return not (type_ == "table" and name == "alembic_version")


def _run(connection: Connection) -> None:
    for schema in SCHEMAS:
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=_include_name,
        version_table_schema="public",
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    engine = create_async_engine(_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
        await connection.commit()
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline (SQL script) migrations are not supported.")
asyncio.run(_run_async())
