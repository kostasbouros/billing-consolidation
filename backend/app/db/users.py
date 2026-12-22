"""Users and their roles (core.app_user, core.user_role).

Reads and returns no password hash and no secret: UserView has no field for one. Rows are never
deleted; a user who leaves is deactivated. The last active administrator always remains.
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.passwords import hash_password, verify_password
from app.auth.permissions import ADMINISTRATOR
from app.db.models import AppUser, Role, UserSession
from app.db.models.core import user_role
from app.db.password_reset import PasswordIsEmail


@dataclass(frozen=True, slots=True)
class UserView:
    id: int
    email: str
    display_name: str
    is_active: bool
    roles: list[str]


class DuplicateEmail(Exception):
    pass


class UnknownRole(Exception):
    pass


class LastAdministrator(Exception):
    """The change would leave no active administrator."""


class WrongPassword(Exception):
    pass


async def _roles_of(db: AsyncSession, user_ids: list[int]) -> dict[int, list[str]]:
    rows = await db.execute(
        select(user_role.c.user_id, Role.code)
        .join(Role, Role.id == user_role.c.role_id)
        .where(user_role.c.user_id.in_(user_ids))
        .order_by(Role.code)
    )
    roles: dict[int, list[str]] = {uid: [] for uid in user_ids}
    for uid, code in rows:
        roles[uid].append(code)
    return roles


async def _views(db: AsyncSession, rows: list[AppUser]) -> list[UserView]:
    roles = await _roles_of(db, [r.id for r in rows])
    return [UserView(r.id, r.email, r.display_name, r.is_active, roles[r.id]) for r in rows]


async def list_users(db: AsyncSession) -> list[UserView]:
    rows = list(await db.scalars(select(AppUser).order_by(func.lower(AppUser.email), AppUser.id)))
    return await _views(db, rows)


async def get_user(db: AsyncSession, user_id: int) -> UserView | None:
    row = await db.get(AppUser, user_id)
    return None if row is None else (await _views(db, [row]))[0]


async def _role_id(db: AsyncSession, code: str) -> int:
    role_id = await db.scalar(select(Role.id).where(Role.code == code))
    if role_id is None:
        raise UnknownRole(code)
    return role_id


async def create_user(
    db: AsyncSession, email: str, display_name: str, roles: list[str]
) -> UserView:
    """A new user has no password: they cannot sign in until a set-password link is used."""
    role_ids = [await _role_id(db, code) for code in dict.fromkeys(roles)]
    user = AppUser(email=email, display_name=display_name)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError:
        raise DuplicateEmail from None
    for role_id in role_ids:
        await db.execute(user_role.insert().values(user_id=user.id, role_id=role_id))
    return (await _views(db, [user]))[0]


async def _ensure_an_administrator_remains(db: AsyncSession) -> None:
    active = await db.scalar(
        select(func.count())
        .select_from(AppUser)
        .join(user_role, user_role.c.user_id == AppUser.id)
        .join(Role, Role.id == user_role.c.role_id)
        .where(Role.code == ADMINISTRATOR, AppUser.is_active.is_(True))
    )
    if not active:
        raise LastAdministrator


async def _serialise_administrator_changes(db: AsyncSession) -> None:
    """Two administrators removing each other at once would each still see the other, and both
    commit. Holding the administrator role row makes such changes take turns."""
    await db.execute(select(Role.id).where(Role.code == ADMINISTRATOR).with_for_update())


Change = tuple[UserView, UserView]
"""(before, after): what the audit row records."""


async def update_user(
    db: AsyncSession, user_id: int, display_name: str | None, is_active: bool | None
) -> Change | None:
    await _serialise_administrator_changes(db)
    row = await db.get(AppUser, user_id, with_for_update=True)
    if row is None:
        return None
    before = (await _views(db, [row]))[0]
    if display_name is not None:
        row.display_name = display_name
    if is_active is not None:
        row.is_active = is_active
    await db.flush()
    await _ensure_an_administrator_remains(db)
    if not row.is_active:  # a deactivated user is signed out everywhere
        await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    return before, (await _views(db, [row]))[0]


async def change_password(
    db: AsyncSession, user_id: int, current: str, new: str, *, keep: str
) -> None:
    """Set a new password; every session of the user except `keep` (a token hash) ends.
    Raising leaves everything unchanged."""
    row = await db.get(AppUser, user_id, with_for_update=True)
    if row is None or row.password_hash is None or not verify_password(row.password_hash, current):
        raise WrongPassword
    if new.casefold() == row.email.casefold():
        raise PasswordIsEmail
    row.password_hash = hash_password(new)
    await db.execute(
        delete(UserSession).where(UserSession.user_id == user_id, UserSession.token_hash != keep)
    )


async def add_role(db: AsyncSession, user_id: int, code: str) -> Change | None:
    row = await db.get(AppUser, user_id)
    if row is None:
        return None
    role_id = await _role_id(db, code)
    before = (await _views(db, [row]))[0]
    held = await db.scalar(
        select(func.count()).where(user_role.c.user_id == user_id, user_role.c.role_id == role_id)
    )
    if not held:
        await db.execute(user_role.insert().values(user_id=user_id, role_id=role_id))
    return before, (await _views(db, [row]))[0]


async def remove_role(db: AsyncSession, user_id: int, code: str) -> Change | None:
    await _serialise_administrator_changes(db)
    row = await db.get(AppUser, user_id)
    if row is None:
        return None
    role_id = await _role_id(db, code)
    before = (await _views(db, [row]))[0]
    await db.execute(
        user_role.delete().where(user_role.c.user_id == user_id, user_role.c.role_id == role_id)
    )
    await _ensure_an_administrator_remains(db)
    return before, (await _views(db, [row]))[0]
