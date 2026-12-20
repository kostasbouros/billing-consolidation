"""Dependencies the routers share. Tests override them with a test database, upload
directory and clock."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings


def get_sm() -> async_sessionmaker[AsyncSession]:
    from app.db.engine import get_sessionmaker  # DB only when not overridden in tests

    sm: async_sessionmaker[AsyncSession] = get_sessionmaker()
    return sm


def get_upload_dir() -> Path:
    return get_settings().upload_dir


def get_now() -> datetime:
    return datetime.now(UTC)
