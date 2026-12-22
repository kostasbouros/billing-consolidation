import hashlib
import re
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
    async def create_session(
        self, user_id: int, token_hash: str, expires_at: datetime, signed_in_at: datetime
    ) -> None: ...
    async def session_times(self, token_hash: str) -> tuple[datetime, datetime] | None:
        """(signed_in_at, expires_at) of the session, or None."""
        ...

    async def extend_session(
        self,
        token_hash: str,
        expires_at: datetime,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Set the new expiry and audit it, in one transaction."""
        ...

    async def get_session_user(self, token_hash: str, now: datetime) -> User | None: ...
    async def delete_session(
        self, token_hash: str, *, ip: str | None = None, user_agent: str | None = None
    ) -> None: ...
    async def record_attempt(
        self,
        email_hash: str,
        ip: str | None,
        at: datetime,
        succeeded: bool,
        *,
        action: str = "auth.login",
        user_id: int | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Store the attempt and its audit row in one transaction: `action` on success,
        `action`_failed otherwise. The actor is user_id on success only."""
        ...

    async def record_refusal(
        self,
        email_hash: str,
        ip: str | None,
        at: datetime,
        *,
        action: str = "auth.login",
        user_id: int | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Audit a locked or rate-limited attempt (`action`_refused). No attempt is stored, so
        a refused try cannot extend the lock."""
        ...

    async def failures_for_email(self, email_hash: str, since: datetime) -> int: ...
    async def failures_for_ip(self, ip: str, since: datetime) -> int: ...


def _utcnow() -> datetime:
    return datetime.now(UTC)


# A refresh never extends a session past this long after sign-in (phase-5 spec).
MAX_SESSION = timedelta(hours=24)


class TooManyAttempts(Exception):
    """Too many failed sign-ins from one address; try again after `retry_after` seconds."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("Too many sign-in attempts")
        self.retry_after = retry_after


def hash_email(email: str) -> str:
    """Attempts are kept under this hash, so the table holds no e-mail addresses."""
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


_TOKEN_FORM = re.compile(r"[A-Za-z0-9_-]{43}")


def is_session_token(value: str) -> bool:
    """True only for a value of the form login makes (secrets.token_urlsafe(32)), so a cookie
    is never echoed back unless it is such a token."""
    return _TOKEN_FORM.fullmatch(value) is not None


def hash_token(token: str) -> str:
    """Only the SHA-256 of a session token is stored, so a database read gives no live session."""
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(
        self,
        repo: AuthRepository,
        *,
        clock: Clock = _utcnow,
        session_ttl_minutes: int = 480,
        max_email_failures: int = 5,
        max_ip_failures: int = 20,
        window_minutes: int = 15,
    ) -> None:
        self._repo = repo
        self._clock = clock
        self._ttl = timedelta(minutes=session_ttl_minutes)
        self._max_email_failures = max_email_failures
        self._max_ip_failures = max_ip_failures
        self._window = timedelta(minutes=window_minutes)

    @property
    def session_ttl_seconds(self) -> int:
        return int(self._ttl.total_seconds())

    async def login(
        self, email: str, password: str, ip: str | None = None, user_agent: str | None = None
    ) -> str | None:
        """Return a new session token, or None. Never says which part was wrong, or whether the
        account is locked. Raises TooManyAttempts when the address has failed too often."""
        now = self._clock()
        since = now - self._window
        email_hash = hash_email(email)
        if ip is not None and await self._repo.failures_for_ip(ip, since) >= self._max_ip_failures:
            await self._repo.record_refusal(email_hash, ip, now, user_agent=user_agent)
            raise TooManyAttempts(int(self._window.total_seconds()))
        if await self._repo.failures_for_email(email_hash, since) >= self._max_email_failures:
            verify_password(_DUMMY_HASH, password)  # locked: not recorded, so it cannot extend
            await self._repo.record_refusal(email_hash, ip, now, user_agent=user_agent)
            return None
        signed_in = await self._check(email, password)
        await self._repo.record_attempt(
            email_hash,
            ip,
            now,
            signed_in is not None,
            user_id=None if signed_in is None else signed_in[1],
            user_agent=user_agent,
        )
        return None if signed_in is None else signed_in[0]

    async def _check(self, email: str, password: str) -> tuple[str, int] | None:
        found = await self._repo.get_credentials(email.strip())
        if found is None:
            verify_password(_DUMMY_HASH, password)
            return None
        user, password_hash = found
        if not verify_password(password_hash, password) or not user.is_active:
            return None
        token = secrets.token_urlsafe(32)
        now = self._clock()
        await self._repo.create_session(user.id, hash_token(token), now + self._ttl, now)
        return token, user.id

    @staticmethod
    def _second_step_key(email: str) -> str:
        """Wrong codes are kept under their own hash, so a correct password (which clears the
        password failures) cannot also clear them."""
        return hash_email("second-step:" + email.strip().lower())

    async def second_step_locked(self, email: str, ip: str | None) -> bool:
        """True after 5 wrong codes for the account in the window. Raises TooManyAttempts when
        the address has failed 20 times. Locked attempts are not recorded, so they cannot
        extend the lock."""
        since = self._clock() - self._window
        if ip is not None and await self._repo.failures_for_ip(ip, since) >= self._max_ip_failures:
            raise TooManyAttempts(int(self._window.total_seconds()))
        failures = await self._repo.failures_for_email(self._second_step_key(email), since)
        return failures >= self._max_email_failures

    async def record_second_step(
        self,
        email: str,
        ip: str | None,
        *,
        succeeded: bool,
        user_id: int | None = None,
        user_agent: str | None = None,
    ) -> None:
        """The actor is the signed-in administrator, on failures too: the password was right."""
        await self._repo.record_attempt(
            self._second_step_key(email),
            ip,
            self._clock(),
            succeeded,
            action="auth.second_step",
            user_id=user_id,
            user_agent=user_agent,
        )

    async def refuse_second_step(
        self, email: str, ip: str | None, *, user_id: int, user_agent: str | None = None
    ) -> None:
        await self._repo.record_refusal(
            self._second_step_key(email),
            ip,
            self._clock(),
            action="auth.second_step",
            user_id=user_id,
            user_agent=user_agent,
        )

    async def user_for_token(self, token: str) -> User | None:
        user = await self._repo.get_session_user(hash_token(token), self._clock())
        return user if user is not None and user.is_active else None

    async def refresh(
        self, token: str, ip: str | None = None, user_agent: str | None = None
    ) -> datetime | None:
        """Extend a live session to now + TTL, capped at 24 hours from sign-in. Returns the new
        expiry, or None when the session is unknown or has ended."""
        now = self._clock()
        token_hash = hash_token(token)
        times = await self._repo.session_times(token_hash)
        if times is None or times[1] <= now:
            return None
        signed_in_at, _ = times
        expires_at = min(now + self._ttl, signed_in_at + MAX_SESSION)
        await self._repo.extend_session(token_hash, expires_at, ip=ip, user_agent=user_agent)
        return expires_at

    async def logout(
        self, token: str, ip: str | None = None, user_agent: str | None = None
    ) -> None:
        await self._repo.delete_session(hash_token(token), ip=ip, user_agent=user_agent)
