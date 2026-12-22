"""User management (plan 6.1). Administrator only; no response carries a secret."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.config import get_settings
from app.db import audit, password_reset, users

router = APIRouter(prefix="/users", tags=["users"])
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Admin = Annotated[User, Depends(require("users:manage"))]
UserId = Annotated[int, Path(ge=1)]
From = Annotated[audit.Origin, Depends(get_origin)]

Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    is_active: bool
    roles: list[str]


class ResetLinkOut(BaseModel):
    url: str
    expires_at: datetime


class UserIn(BaseModel):
    email: Email
    display_name: DisplayName
    roles: list[str] = Field(default_factory=list, max_length=10)


class UserPatch(BaseModel):
    display_name: DisplayName | None = None
    is_active: bool | None = None


class RoleIn(BaseModel):
    role: str = Field(max_length=50)


def _not_found(user_id: int) -> Problem:
    return Problem(status.HTTP_404_NOT_FOUND, f"User {user_id} not found")


def _last_admin() -> Problem:
    return Problem(status.HTTP_409_CONFLICT, "At least one active administrator must remain")


def _unknown_role(code: str) -> Problem:
    return Problem(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Unknown role {code!r}")


def _not_self(actor: User, user_id: int) -> None:
    if actor.id == user_id:
        raise Problem(status.HTTP_403_FORBIDDEN, "You cannot change your own roles")


async def _audit_change(
    db: AsyncSession, actor: User, origin: audit.Origin, action: str, change: users.Change
) -> None:
    """One row per real change; a repeat that changes nothing leaves none."""
    before, after = change
    if before != after:
        await audit.record(
            db,
            actor_id=actor.id,
            action=action,
            entity="user",
            entity_id=after.id,
            before=asdict(before),
            after=asdict(after),
            origin=origin,
        )


@router.get("")
async def list_users(sm: Sm, _: Admin) -> list[UserOut]:
    async with sm() as db:
        return [UserOut(**asdict(v)) for v in await users.list_users(db)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "E-mail already in use"}, 422: {}},
)
async def create_user(body: UserIn, sm: Sm, actor: Admin, origin: From) -> UserOut:
    """Creates a user with no password; they set one with a link an administrator issues."""
    try:
        async with sm.begin() as db:
            view = await users.create_user(db, body.email, body.display_name, body.roles)
            await audit.record(
                db,
                actor_id=actor.id,
                action="user.create",
                entity="user",
                entity_id=view.id,
                after=asdict(view),
                origin=origin,
            )
    except users.DuplicateEmail:
        raise Problem(status.HTTP_409_CONFLICT, "That e-mail is already in use") from None
    except users.UnknownRole as exc:
        raise _unknown_role(str(exc)) from None
    return UserOut(**asdict(view))


@router.get("/{user_id}", responses={404: {}})
async def get_user(user_id: UserId, sm: Sm, _: Admin) -> UserOut:
    async with sm() as db:
        view = await users.get_user(db, user_id)
    if view is None:
        raise _not_found(user_id)
    return UserOut(**asdict(view))


@router.patch("/{user_id}", responses={404: {}, 409: {}})
async def patch_user(
    user_id: UserId, body: UserPatch, sm: Sm, actor: Admin, origin: From
) -> UserOut:
    try:
        async with sm.begin() as db:
            change = await users.update_user(db, user_id, body.display_name, body.is_active)
            if change is not None:
                await _audit_change(db, actor, origin, "user.update", change)
    except users.LastAdministrator:
        raise _last_admin() from None
    if change is None:
        raise _not_found(user_id)
    return UserOut(**asdict(change[1]))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT, responses={404: {}, 409: {}})
async def deactivate_user(user_id: UserId, sm: Sm, actor: Admin, origin: From) -> Response:
    """Deactivates; the row is never removed, so the audit trail keeps its actor."""
    try:
        async with sm.begin() as db:
            change = await users.update_user(db, user_id, None, False)
            if change is not None:
                await _audit_change(db, actor, origin, "user.deactivate", change)
    except users.LastAdministrator:
        raise _last_admin() from None
    if change is None:
        raise _not_found(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{user_id}/roles", responses={403: {}, 404: {}, 422: {}})
async def add_role(user_id: UserId, body: RoleIn, sm: Sm, actor: Admin, origin: From) -> UserOut:
    _not_self(actor, user_id)
    try:
        async with sm.begin() as db:
            change = await users.add_role(db, user_id, body.role)
            if change is not None:
                await _audit_change(db, actor, origin, "user.role_add", change)
    except users.UnknownRole:
        raise _unknown_role(body.role) from None
    if change is None:
        raise _not_found(user_id)
    return UserOut(**asdict(change[1]))


@router.delete("/{user_id}/roles/{role}", responses={403: {}, 404: {}, 409: {}, 422: {}})
async def remove_role(user_id: UserId, role: str, sm: Sm, actor: Admin, origin: From) -> UserOut:
    _not_self(actor, user_id)
    try:
        async with sm.begin() as db:
            change = await users.remove_role(db, user_id, role)
            if change is not None:
                await _audit_change(db, actor, origin, "user.role_remove", change)
    except users.LastAdministrator:
        raise _last_admin() from None
    except users.UnknownRole:
        raise _unknown_role(role) from None
    if change is None:
        raise _not_found(user_id)
    return UserOut(**asdict(change[1]))


@router.post("/{user_id}/reset-link", responses={404: {}})
async def issue_reset_link(
    user_id: UserId,
    sm: Sm,
    actor: Admin,
    origin: From,
    now: Annotated[datetime, Depends(get_now)],
) -> ResetLinkOut:
    """A one-time set-password link, shown once and valid for 24 hours. The token sits in the
    URL fragment, so it never reaches a server or proxy log. Not stored: only its hash is."""
    async with sm.begin() as db:
        issued = await password_reset.issue(db, user_id, actor.id, now)
        if issued is not None:
            await audit.record(
                db,
                actor_id=actor.id,
                action="user.reset_link",
                entity="password_reset",
                entity_id=issued.row["id"],
                after=issued.row,
                origin=origin,
            )
    if issued is None:
        raise _not_found(user_id)
    base = get_settings().public_base_url.rstrip("/")
    return ResetLinkOut(
        url=f"{base}/set-password#token={issued.token}", expires_at=issued.expires_at
    )
