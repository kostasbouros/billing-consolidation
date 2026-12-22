import ipaddress
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.models import User
from app.db import audit
from app.db.engine import get_sessionmaker
from app.db.models.core import (
    AppUser,
    LoginAttempt,
    Permission,
    Role,
    UserSession,
    role_permission,
    user_role,
)


class SqlAuthRepository:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession] | None = None) -> None:
        self._sm = sessionmaker or get_sessionmaker()

    async def _to_user(self, db: AsyncSession, row: AppUser, mfa_verified: bool = True) -> User:
        perms = await db.scalars(
            select(Permission.code)
            .join(role_permission, role_permission.c.permission_id == Permission.id)
            .join(user_role, user_role.c.role_id == role_permission.c.role_id)
            .where(user_role.c.user_id == row.id)
        )
        roles = await db.scalars(
            select(Role.code)
            .join(user_role, user_role.c.role_id == Role.id)
            .where(user_role.c.user_id == row.id)
        )
        return User(
            id=row.id,
            email=row.email,
            display_name=row.display_name,
            is_active=row.is_active,
            permissions=frozenset(perms),
            roles=frozenset(roles),
            totp_enrolled=row.totp_confirmed_at is not None,
            mfa_verified=mfa_verified,
        )

    async def get_credentials(self, email: str) -> tuple[User, str] | None:
        async with self._sm() as db:
            row = await db.scalar(select(AppUser).where(func.lower(AppUser.email) == email.lower()))
            if row is None or row.password_hash is None:
                return None
            return await self._to_user(db, row), row.password_hash

    async def create_session(
        self, user_id: int, token_hash: str, expires_at: datetime, signed_in_at: datetime
    ) -> None:
        async with self._sm.begin() as db:
            # created_at is the sign-in time, on the same clock as expires_at.
            db.add(
                UserSession(
                    user_id=user_id,
                    token_hash=token_hash,
                    expires_at=expires_at,
                    created_at=signed_in_at,
                )
            )
            user = await db.get(AppUser, user_id)
            if user is not None:
                user.last_login_at = func.now()

    async def session_times(self, token_hash: str) -> tuple[datetime, datetime] | None:
        async with self._sm() as db:
            found = (
                await db.execute(
                    select(UserSession.created_at, UserSession.expires_at).where(
                        UserSession.token_hash == token_hash
                    )
                )
            ).first()
            return None if found is None else (found[0], found[1])

    async def extend_session(
        self,
        token_hash: str,
        expires_at: datetime,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        async with self._sm.begin() as db:
            row = await db.scalar(
                select(UserSession).where(UserSession.token_hash == token_hash).with_for_update()
            )
            if row is None:
                return
            before = audit.snapshot(row)
            row.expires_at = expires_at
            await db.flush()
            await db.refresh(row)  # updated_at is set by the database
            await audit.record(
                db,
                actor_id=row.user_id,
                action="auth.refresh",
                entity="session",
                entity_id=row.id,
                before=before,
                after=audit.snapshot(row),
                ip=ip,
                user_agent=user_agent,
            )

    async def get_session_user(self, token_hash: str, now: datetime) -> User | None:
        async with self._sm() as db:
            found = (
                await db.execute(
                    select(AppUser, UserSession.mfa_verified_at)
                    .join(UserSession, UserSession.user_id == AppUser.id)
                    .where(UserSession.token_hash == token_hash, UserSession.expires_at > now)
                )
            ).first()
            if found is None:
                return None
            row, verified_at = found
            return await self._to_user(db, row, mfa_verified=verified_at is not None)

    async def delete_session(
        self, token_hash: str, *, ip: str | None = None, user_agent: str | None = None
    ) -> None:
        async with self._sm.begin() as db:
            row = await db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))
            if row is None:
                return
            before = {
                "id": row.id,
                "user_id": row.user_id,
                "expires_at": row.expires_at,
                "mfa_verified_at": row.mfa_verified_at,
            }
            await db.delete(row)
            await audit.record(
                db,
                actor_id=row.user_id,
                action="auth.logout",
                entity="session",
                entity_id=row.id,
                before=before,
                ip=ip,
                user_agent=user_agent,
            )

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
        async with self._sm.begin() as db:
            attempt = LoginAttempt(
                email_hash=email_hash, ip=_valid_ip(ip), at=at, succeeded=succeeded
            )
            db.add(attempt)
            await db.flush()
            await audit.record(
                db,
                actor_id=user_id,
                action=action if succeeded else f"{action}_failed",
                entity="login_attempt",
                entity_id=attempt.id,
                after={
                    "id": attempt.id,
                    "email_hash": email_hash,
                    "at": at,
                    "succeeded": succeeded,
                },
                ip=ip,
                user_agent=user_agent,
            )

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
        async with self._sm.begin() as db:
            await audit.record(
                db,
                actor_id=user_id,
                action=f"{action}_refused",
                entity="login_attempt",
                after={"email_hash": email_hash, "at": at, "succeeded": False},
                ip=ip,
                user_agent=user_agent,
            )

    async def failures_for_email(self, email_hash: str, since: datetime) -> int:
        """Failures in the window after the last success (by id: several can share a time)."""
        async with self._sm() as db:
            last_ok = (
                select(func.max(LoginAttempt.id))
                .where(
                    LoginAttempt.email_hash == email_hash,
                    LoginAttempt.at > since,
                    LoginAttempt.succeeded.is_(True),
                )
                .scalar_subquery()
            )
            count = await db.scalar(
                select(func.count())
                .select_from(LoginAttempt)
                .where(
                    LoginAttempt.email_hash == email_hash,
                    LoginAttempt.at > since,
                    LoginAttempt.succeeded.is_(False),
                    LoginAttempt.id > func.coalesce(last_ok, 0),
                )
            )
            return int(count or 0)

    async def failures_for_ip(self, ip: str, since: datetime) -> int:
        valid = _valid_ip(ip)
        if valid is None:
            return 0
        async with self._sm() as db:
            count = await db.scalar(
                select(func.count())
                .select_from(LoginAttempt)
                .where(
                    LoginAttempt.ip == valid,
                    LoginAttempt.at > since,
                    LoginAttempt.succeeded.is_(False),
                )
            )
            return int(count or 0)


def _valid_ip(ip: str | None) -> str | None:
    """The column is INET: anything that is not an address is stored as NULL, never an error."""
    if ip is None:
        return None
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None
