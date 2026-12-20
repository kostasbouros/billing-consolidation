from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.models import User
from app.db.engine import get_sessionmaker
from app.db.models.core import AppUser, Permission, UserSession, role_permission, user_role


class SqlAuthRepository:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession] | None = None) -> None:
        self._sm = sessionmaker or get_sessionmaker()

    async def _to_user(self, db: AsyncSession, row: AppUser) -> User:
        perms = await db.scalars(
            select(Permission.code)
            .join(role_permission, role_permission.c.permission_id == Permission.id)
            .join(user_role, user_role.c.role_id == role_permission.c.role_id)
            .where(user_role.c.user_id == row.id)
        )
        return User(
            id=row.id,
            email=row.email,
            display_name=row.display_name,
            is_active=row.is_active,
            permissions=frozenset(perms),
        )

    async def get_credentials(self, email: str) -> tuple[User, str] | None:
        async with self._sm() as db:
            row = await db.scalar(select(AppUser).where(func.lower(AppUser.email) == email.lower()))
            if row is None or row.password_hash is None:
                return None
            return await self._to_user(db, row), row.password_hash

    async def create_session(self, user_id: int, token_hash: str, expires_at: datetime) -> None:
        async with self._sm.begin() as db:
            db.add(UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at))
            user = await db.get(AppUser, user_id)
            if user is not None:
                user.last_login_at = func.now()

    async def get_session_user(self, token_hash: str, now: datetime) -> User | None:
        async with self._sm() as db:
            row = await db.scalar(
                select(AppUser)
                .join(UserSession, UserSession.user_id == AppUser.id)
                .where(UserSession.token_hash == token_hash, UserSession.expires_at > now)
            )
            return await self._to_user(db, row) if row else None

    async def delete_session(self, token_hash: str) -> None:
        async with self._sm.begin() as db:
            await db.execute(delete(UserSession).where(UserSession.token_hash == token_hash))
