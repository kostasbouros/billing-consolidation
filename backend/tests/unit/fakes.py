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

    async def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None:
        self.sessions[token_hash] = (user_id, expires_at)

    async def get_session_user(self, token_hash: str, now: datetime) -> User | None:
        found = self.sessions.get(token_hash)
        if found is None or found[1] <= now:
            return None
        user_id = found[0]
        return next((r.user for r in self._users.values() if r.user.id == user_id), None)

    async def delete_session(self, token_hash: str) -> None:
        self.sessions.pop(token_hash, None)
