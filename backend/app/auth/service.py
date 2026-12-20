import hashlib
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from app.auth.models import User
from app.auth.passwords import hash_password, verify_password

Clock = Callable[[], datetime]

# Verified against when the email is unknown, so a miss costs the same time as a wrong password.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


class AuthRepository(Protocol):
    async def get_credentials(self, email: str) -> tuple[User, str] | None: ...
    async def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None: ...
    async def get_session_user(self, token_hash: str, now: datetime) -> User | None: ...
    async def delete_session(self, token_hash: str) -> None: ...


def _utcnow() -> datetime:
    return datetime.now(UTC)


def hash_token(token: str) -> str:
    """Only the SHA-256 of a session token is stored, so a database read gives no live session."""
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(
        self, repo: AuthRepository, *, clock: Clock = _utcnow, session_ttl_minutes: int = 480
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._ttl = timedelta(minutes=session_ttl_minutes)

    async def login(self, email: str, password: str) -> str | None:
        """Return a new session token, or None. Never says which part was wrong."""
        found = await self._repo.get_credentials(email.strip())
        if found is None:
            verify_password(_DUMMY_HASH, password)
            return None
        user, password_hash = found
        if not verify_password(password_hash, password) or not user.is_active:
            return None
        token = secrets.token_urlsafe(32)
        await self._repo.create_session(user.id, hash_token(token), self._clock() + self._ttl)
        return token

    async def user_for_token(self, token: str) -> User | None:
        user = await self._repo.get_session_user(hash_token(token), self._clock())
        return user if user is not None and user.is_active else None

    async def logout(self, token: str) -> None:
        await self._repo.delete_session(hash_token(token))
