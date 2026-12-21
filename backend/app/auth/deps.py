from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status

from app.api.problems import Problem
from app.auth.models import User
from app.auth.service import AuthService
from app.config import get_settings

SESSION_COOKIE = "portal_session"


def get_auth_service() -> AuthService:
    from app.db.auth_repository import SqlAuthRepository  # DB only when not overridden in tests

    return AuthService(SqlAuthRepository(), session_ttl_minutes=get_settings().session_ttl_minutes)


async def session_user(
    service: Annotated[AuthService, Depends(get_auth_service)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    user = await service.user_for_token(token) if token else None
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
