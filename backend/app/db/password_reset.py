"""One-time set-password links (phase 5). An administrator issues one and passes it on; no
e-mail is sent. Only the SHA-256 of the token is stored. The token and the new password are
never logged."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password
from app.db.models import AppUser, PasswordResetToken, UserSession

LINK_TTL = timedelta(hours=24)


class InvalidResetLink(Exception):
    """Wrong, already used or expired: deliberately not told apart."""


class PasswordIsEmail(Exception):
    pass


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Issued:
    token: str
    expires_at: datetime
    row: dict[str, Any]
    """The stored row for the audit log; the allow-list keeps the hash out."""


@dataclass(frozen=True, slots=True)
class Redeemed:
    user_id: int
    before: dict[str, Any]
    after: dict[str, Any]


def _row(r: PasswordResetToken) -> dict[str, Any]:
    return {
        "id": r.id,
        "user_id": r.user_id,
        "expires_at": r.expires_at,
        "used_at": r.used_at,
        "created_by": r.created_by,
    }


async def issue(
    db: AsyncSession, user_id: int, issued_by: int | None, now: datetime
) -> Issued | None:
    """A new token for the user, or None if there is no such user. Earlier unused links for
    the same user stop working."""
    if await db.get(AppUser, user_id) is None:
        return None
    await db.execute(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
        )
    )
    token = secrets.token_urlsafe(32)
    expires_at = now + LINK_TTL
    row = PasswordResetToken(
        user_id=user_id, token_hash=_hash(token), expires_at=expires_at, created_by=issued_by
    )
    db.add(row)
    await db.flush()
    return Issued(token, expires_at, _row(row))


async def redeem(db: AsyncSession, token: str, new_password: str, now: datetime) -> Redeemed:
    """Set the password, use the link up and end all of that user's sessions. Raising leaves
    everything unchanged, so a refused password does not use the link up."""
    row = await db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == _hash(token))
        .with_for_update()
    )
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise InvalidResetLink
    user = await db.get(AppUser, row.user_id)
    if user is None:  # cannot happen (cascade); treated like a bad link
        raise InvalidResetLink
    if new_password.casefold() == user.email.casefold():
        raise PasswordIsEmail
    before = _row(row)
    user.password_hash = hash_password(new_password)
    row.used_at = now
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    return Redeemed(user.id, before, _row(row))
