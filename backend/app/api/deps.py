"""Dependencies the routers share. Tests override them with a test database, upload
directory and clock."""

from datetime import UTC, datetime
from pathlib import Path

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.problems import Problem
from app.auth.secret_box import SecretBox, SecretBoxError
from app.config import get_settings
from app.db.audit import Origin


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


def get_origin(request: Request) -> Origin:
    """The client address and user agent for audit rows."""
    return Origin(
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


def get_now() -> datetime:
    return datetime.now(UTC)


def get_summary_enabled() -> bool:
    """Whether an AI provider is configured (AI_SUMMARY_PROVIDER): summaries and translations."""
    from app.config import get_settings

    return bool(get_settings().ai_summary_provider)


def get_builder_enabled() -> bool:
    """Whether dashboards may use the general 'measure' widget (DASHBOARD_BUILDER)."""
    return get_settings().dashboard_builder
