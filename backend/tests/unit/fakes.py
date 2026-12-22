"""In-memory stand-ins for the Postgres auth repository and the clock."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.auth.models import User
from app.auth.passwords import hash_password


@dataclass
class FakeClock:
    now: datetime = field(default_factory=lambda: datetime(2026, 12, 20, 9, 0, tzinfo=UTC))

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs: float) -> None:
        self.now += timedelta(**kwargs)


@dataclass
class _Row:
    user: User
    password_hash: str


class FakeAuthRepository:
    def __init__(self) -> None:
        self._users: dict[str, _Row] = {}
        self.sessions: dict[str, tuple[int, datetime]] = {}
        self.signed_in: dict[str, datetime] = {}
        self.attempts: list[tuple[str, str | None, datetime, bool]] = []
        self.refusals: list[tuple[str, str]] = []

    def add_user(
        self,
        email: str,
        password: str,
        permissions: set[str] | None = None,
        *,
        is_active: bool = True,
    ) -> User:
        user = User(
            id=len(self._users) + 1,
            email=email,
            display_name=email.split("@")[0],
            is_active=is_active,
            permissions=frozenset(permissions or set()),
        )
        self._users[email.lower()] = _Row(user, hash_password(password))
        return user

    async def get_credentials(self, email: str) -> tuple[User, str] | None:
        row = self._users.get(email.lower())
        return (row.user, row.password_hash) if row else None

    async def create_session(
        self, user_id: int, token_hash: str, expires_at: datetime, signed_in_at: datetime
    ) -> None:
        self.sessions[token_hash] = (user_id, expires_at)
        self.signed_in[token_hash] = signed_in_at

    async def session_times(self, token_hash: str) -> tuple[datetime, datetime] | None:
        found = self.sessions.get(token_hash)
        return None if found is None else (self.signed_in[token_hash], found[1])

    async def extend_session(
        self,
        token_hash: str,
        expires_at: datetime,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        self.sessions[token_hash] = (self.sessions[token_hash][0], expires_at)

    async def get_session_user(self, token_hash: str, now: datetime) -> User | None:
        found = self.sessions.get(token_hash)
        if found is None or found[1] <= now:
            return None
        user_id = found[0]
        return next((r.user for r in self._users.values() if r.user.id == user_id), None)

    async def delete_session(
        self, token_hash: str, *, ip: str | None = None, user_agent: str | None = None
    ) -> None:
        self.sessions.pop(token_hash, None)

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
        self.attempts.append((email_hash, ip, at, succeeded))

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
        self.refusals.append((email_hash, action))

    async def failures_for_email(self, email_hash: str, since: datetime) -> int:
        """Failures in the window that came after the last success."""
        mine = [a for a in self.attempts if a[0] == email_hash and a[2] > since]
        count = 0
        for _, _, _, succeeded in mine:  # recorded order, like the table's id
            count = 0 if succeeded else count + 1
        return count

    async def failures_for_ip(self, ip: str, since: datetime) -> int:
        return sum(1 for a in self.attempts if a[1] == ip and not a[3] and a[2] > since)
