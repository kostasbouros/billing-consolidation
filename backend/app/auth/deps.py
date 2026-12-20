from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status

from app.auth.models import User
from app.auth.service import AuthService
from app.config import get_settings

SESSION_COOKIE = "portal_session"


def get_auth_service() -> AuthService:
    from app.db.auth_repository import SqlAuthRepository  # DB only when not overridden in tests

    return AuthService(SqlAuthRepository(), session_ttl_minutes=get_settings().session_ttl_minutes)


async def current_user(
    service: Annotated[AuthService, Depends(get_auth_service)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    user = await service.user_for_token(token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


def require(permission: str | None = None) -> Callable[..., Awaitable[User]]:
    """Endpoint guard. require() = any signed-in user; require("x:y") = that permission too."""

    async def guard(user: Annotated[User, Depends(current_user)]) -> User:
        if permission is not None and permission not in user.permissions:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission")
        return user

    return guard
