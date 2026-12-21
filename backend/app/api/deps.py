"""Dependencies the routers share. Tests override them with a test database, upload
directory and clock."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.problems import Problem
from app.auth.secret_box import SecretBox, SecretBoxError
from app.config import get_settings


def get_sm() -> async_sessionmaker[AsyncSession]:
    from app.db.engine import get_sessionmaker  # DB only when not overridden in tests

    sm: async_sessionmaker[AsyncSession] = get_sessionmaker()
    return sm


def get_upload_dir() -> Path:
    return get_settings().upload_dir


def get_secret_box() -> SecretBox:
    """Encrypts stored TOTP secrets; refuses (503) when no key is configured."""
    key = get_settings().totp_encryption_key
    try:
        return SecretBox(key.get_secret_value() if key else "")
    except SecretBoxError:
        raise Problem(503, "Two-factor sign-in is not configured on this server") from None


def get_now() -> datetime:
    return datetime.now(UTC)
