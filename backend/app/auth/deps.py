from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.problems import Problem
from app.auth.models import User
from app.auth.service import AuthService

SESSION_COOKIE = "portal_session"
AUTH_SETTINGS = [
    "session_ttl_minutes",
    "lockout_max_email_failures",
    "lockout_max_ip_failures",
    "lockout_window_minutes",
]


async def get_auth_service(
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
) -> AuthService:
    """The sign-in limits and session length come from the settings table (phase-5 spec)."""
    from app.db import settings  # DB only when not overridden in tests
    from app.db.auth_repository import SqlAuthRepository

    async with sm() as db:
        v = await settings.values(db, AUTH_SETTINGS)
    return AuthService(
        SqlAuthRepository(sm),
        session_ttl_minutes=v["session_ttl_minutes"],
        max_email_failures=v["lockout_max_email_failures"],
        max_ip_failures=v["lockout_max_ip_failures"],
        window_minutes=v["lockout_window_minutes"],
    )


def session_token(token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None) -> str:
    """No cookie, no session: refused before anything reads the database."""
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return token


async def session_user(
    # Declared first: FastAPI resolves dependencies in order, so a missing cookie is refused
    # before get_auth_service reads the settings table.
    token: Annotated[str, Depends(session_token)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    user = await service.user_for_token(token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


async def current_user(user: Annotated[User, Depends(session_user)]) -> User:
    """A signed-in user whose sign-in is complete. An administrator must first pass the second
    step (or enrol); until then the answer is 403 with the step still to do."""
    if user.mfa_state != "ok":
        raise Problem(
            status.HTTP_403_FORBIDDEN, "Complete two-factor sign-in first", mfa=user.mfa_state
        )
    return user


def require(
    permission: str | None = None, *, allow_unverified: bool = False
) -> Callable[..., Awaitable[User]]:
    """Endpoint guard. require() = any signed-in user; require("x:y") = that permission too.
    allow_unverified is only for the endpoints that finish the sign-in itself."""
    session = session_user if allow_unverified else current_user

    async def guard(user: Annotated[User, Depends(session)]) -> User:
        if permission is not None and permission not in user.permissions:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission")
        return user

    return guard
