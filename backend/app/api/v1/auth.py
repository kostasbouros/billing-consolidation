from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_sm
from app.api.problems import Problem
from app.auth.csrf import CSRF_COOKIE, csrf_token_for
from app.auth.deps import SESSION_COOKIE, get_auth_service, require
from app.auth.models import User
from app.auth.service import AuthService, TooManyAttempts
from app.config import get_settings
from app.db import password_reset

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class Me(BaseModel):
    id: int
    email: str
    display_name: str
    permissions: list[str]
    csrf_token: str


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT, responses={401: {}, 429: {}})
async def login(
    body: LoginRequest,
    request: Request,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    ip = request.client.host if request.client else None
    try:
        token = await service.login(body.email, body.password, ip)
    except TooManyAttempts as too_many:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many sign-in attempts",
            headers={"Retry-After": str(too_many.retry_after)},
        ) from too_many
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    settings = get_settings()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )
    # Readable by the page (not httpOnly) so it can send the token back in a header.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token_for(token),
        max_age=settings.session_ttl_minutes * 60,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    service: Annotated[AuthService, Depends(get_auth_service)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Response:
    if token:
        await service.logout(token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/api")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/me", responses={401: {}})
async def me(request: Request, user: Annotated[User, Depends(require())]) -> Me:
    return Me(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        permissions=sorted(user.permissions),
        csrf_token=csrf_token_for(request.cookies[SESSION_COOKIE]),
    )


class PasswordReset(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=12, max_length=256)


@router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={400: {"description": "Link wrong, used or expired"}, 422: {}},
)
async def reset_password(
    body: PasswordReset,
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
    now: Annotated[datetime, Depends(get_now)],
) -> Response:
    """Set a password with an administrator's one-time link. Needs no session; ends every
    session of that user."""
    try:
        async with sm.begin() as db:
            await password_reset.redeem(db, body.token, body.new_password, now)
    except password_reset.InvalidResetLink:
        raise Problem(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired") from None
    except password_reset.PasswordIsEmail:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "The password cannot be your e-mail address"
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
