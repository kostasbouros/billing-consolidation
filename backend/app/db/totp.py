"""TOTP enrolment storage (phase 5). The secret is encrypted before it is stored and returned
only once, at enrolment. Recovery codes are shown once and kept only as SHA-256 hashes. Neither
the secret nor a code is ever logged."""

import hashlib
import secrets
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import totp
from app.auth.permissions import ADMINISTRATOR
from app.auth.secret_box import SecretBox
from app.db.models import AppUser, RecoveryCode, Role, UserSession
from app.db.models.core import user_role

RECOVERY_CODE_COUNT = 8
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"  # base32, so no 0/O or 1/I to misread


class AlreadyEnrolled(Exception):
    pass


class NotEnrolling(Exception):
    """No secret has been issued yet."""


class WrongCode(Exception):
    pass


class NotEnrolled(Exception):
    """The second step was asked for before any enrolment was confirmed."""


async def is_administrator(db: AsyncSession, user_id: int) -> bool:
    found = await db.scalar(
        select(func.count())
        .select_from(user_role)
        .join(Role, Role.id == user_role.c.role_id)
        .where(user_role.c.user_id == user_id, Role.code == ADMINISTRATOR)
    )
    return bool(found)


def hash_recovery_code(code: str) -> str:
    """Case and dashes do not matter when a person types one back."""
    normal = "".join(code.split()).replace("-", "").upper()
    return hashlib.sha256(normal.encode()).hexdigest()


def _new_recovery_code() -> str:
    letters = "".join(secrets.choice(_ALPHABET) for _ in range(10))
    return f"{letters[:5]}-{letters[5:]}"


async def _user(db: AsyncSession, user_id: int) -> AppUser:
    user = await db.get(AppUser, user_id, with_for_update=True)
    assert user is not None  # the caller holds a live session for this user
    return user


async def enroll(db: AsyncSession, box: SecretBox, user_id: int) -> str:
    """A fresh secret, replacing any earlier unconfirmed one. Returns it, once."""
    user = await _user(db, user_id)
    if user.totp_confirmed_at is not None:
        raise AlreadyEnrolled
    secret = totp.generate_secret()
    user.totp_secret_enc = box.encrypt(secret)
    return secret


async def confirm(
    db: AsyncSession, box: SecretBox, user_id: int, code: str, now: datetime
) -> list[str]:
    """Check the first code; on success the user is enrolled and gets their recovery codes."""
    user = await _user(db, user_id)
    if user.totp_confirmed_at is not None:
        raise AlreadyEnrolled
    if user.totp_secret_enc is None:
        raise NotEnrolling
    step = totp.verify(box.decrypt(user.totp_secret_enc), code, int(now.timestamp()))
    if step is None:
        raise WrongCode
    user.totp_confirmed_at = now
    user.totp_last_step = step
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    db.add_all(RecoveryCode(user_id=user_id, code_hash=hash_recovery_code(c)) for c in codes)
    return codes


async def mark_session_verified(db: AsyncSession, token_hash: str, now: datetime) -> None:
    await db.execute(
        update(UserSession).where(UserSession.token_hash == token_hash).values(mfa_verified_at=now)
    )


def _six_digits(code: str) -> bool:
    cleaned = "".join(code.split())
    return len(cleaned) == totp.DIGITS and cleaned.isascii() and cleaned.isdigit()


async def verify_second_step(
    db: AsyncSession, box: SecretBox, user_id: int, code: str, now: datetime
) -> bool:
    """A TOTP code or a recovery code. A TOTP code counts only if its step is newer than the
    last one accepted, so it works once; a recovery code works once. Wrong codes change
    nothing."""
    user = await _user(db, user_id)
    if user.totp_confirmed_at is None or user.totp_secret_enc is None:
        raise NotEnrolled
    if _six_digits(code):
        step = totp.verify(box.decrypt(user.totp_secret_enc), code, int(now.timestamp()))
        if step is None or (user.totp_last_step is not None and step <= user.totp_last_step):
            return False
        user.totp_last_step = step
        return True
    row = await db.scalar(
        select(RecoveryCode)
        .where(
            RecoveryCode.user_id == user_id,
            RecoveryCode.code_hash == hash_recovery_code(code),
            RecoveryCode.used_at.is_(None),
        )
        .with_for_update()
    )
    if row is None:
        return False
    row.used_at = now
    return True
