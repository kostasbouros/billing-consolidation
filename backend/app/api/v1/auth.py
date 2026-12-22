from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_secret_box, get_sm
from app.api.problems import Problem
from app.auth import totp
from app.auth.csrf import CSRF_COOKIE, csrf_token_for
from app.auth.deps import SESSION_COOKIE, get_auth_service, require
from app.auth.models import User
from app.auth.secret_box import SecretBox
from app.auth.service import AuthService, TooManyAttempts, hash_token, is_session_token
from app.config import get_settings
from app.db import audit, password_reset, users
from app.db import totp as totp_db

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
    # ok, or what an administrator still has to do: code_required or enrolment_required.
    mfa: Literal["ok", "code_required", "enrolment_required"]


@router.post("/login", status_code=status.HTTP_204_NO_CONTENT, responses={401: {}, 429: {}})
async def login(
    body: LoginRequest,
    service: Annotated[AuthService, Depends(get_auth_service)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> Response:
    try:
        token = await service.login(body.email, body.password, origin.ip, origin.user_agent)
    except TooManyAttempts as too_many:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many sign-in attempts",
            headers={"Retry-After": str(too_many.retry_after)},
        ) from too_many
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return _with_session_cookies(token, service.session_ttl_seconds)


def _with_session_cookies(token: str, max_age: int) -> Response:
    settings = get_settings()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/api",
    )
    # Readable by the page (not httpOnly) so it can send the token back in a header.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token_for(token),
        max_age=max_age,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT, responses={401: {}})
async def refresh(
    request: Request,
    _: Annotated[User, Depends(require(allow_unverified=True))],
    service: Annotated[AuthService, Depends(get_auth_service)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> Response:
    """Extend this session by the session TTL, never past 24 hours from sign-in."""
    token = request.cookies[SESSION_COOKIE]
    if not is_session_token(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    expires_at = await service.refresh(token, origin.ip, origin.user_agent)
    if expires_at is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    max_age = max(0, int((expires_at - datetime.now(UTC)).total_seconds()))
    return _with_session_cookies(token, max_age)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={400: {"description": "The current password is wrong"}, 401: {}, 422: {}},
)
async def change_password(
    body: PasswordChange,
    request: Request,
    user: Annotated[User, Depends(require())],
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> Response:
    """Change one's own password. This session stays; every other session of the user ends."""
    try:
        async with sm.begin() as db:
            await users.change_password(
                db,
                user.id,
                body.current_password,
                body.new_password,
                keep=hash_token(request.cookies[SESSION_COOKIE]),
            )
            await audit.record(
                db,
                actor_id=user.id,
                action="auth.password_change",
                entity="user",
                entity_id=user.id,
                origin=origin,
            )
    except users.WrongPassword:
        raise Problem(status.HTTP_400_BAD_REQUEST, "The current password is wrong") from None
    except password_reset.PasswordIsEmail:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "The password cannot be your e-mail address"
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    service: Annotated[AuthService, Depends(get_auth_service)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Response:
    if token:
        await service.logout(token, origin.ip, origin.user_agent)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/api")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return response


@router.get("/me", responses={401: {}})
async def me(
    request: Request, user: Annotated[User, Depends(require(allow_unverified=True))]
) -> Me:
    """Who is signed in, and whether an administrator still has the second step to do. Until
    then no permission is listed, because none works."""
    state = user.mfa_state
    return Me(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        permissions=sorted(user.permissions) if state == "ok" else [],
        csrf_token=csrf_token_for(request.cookies[SESSION_COOKIE]),
        mfa=state,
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
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> Response:
    """Set a password with an administrator's one-time link. Needs no session; ends every
    session of that user."""
    try:
        async with sm.begin() as db:
            done = await password_reset.redeem(db, body.token, body.new_password, now)
            await audit.record(
                db,
                actor_id=done.user_id,
                action="user.password_reset",
                entity="password_reset",
                entity_id=done.after["id"],
                before=done.before,
                after=done.after,
                origin=origin,
            )
    except password_reset.InvalidResetLink:
        raise Problem(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired") from None
    except password_reset.PasswordIsEmail:
        raise Problem(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "The password cannot be your e-mail address"
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class TotpEnrolment(BaseModel):
    secret: str
    otpauth_uri: str


class TotpConfirm(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class RecoveryCodes(BaseModel):
    recovery_codes: list[str]


Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Box = Annotated[SecretBox, Depends(get_secret_box)]
# These finish the sign-in, so they answer before the second step is done.
CurrentUser = Annotated[User, Depends(require(allow_unverified=True))]
From = Annotated[audit.Origin, Depends(get_origin)]


async def _administrators_only(user: CurrentUser, sm: Sm) -> User:
    """A dependency, so it refuses before the request body is even read."""
    async with sm() as db:
        if not await totp_db.is_administrator(db, user.id):
            raise Problem(status.HTTP_403_FORBIDDEN, "Two-factor sign-in is for administrators")
    return user


TotpUser = Annotated[User, Depends(_administrators_only)]


@router.post("/totp/enroll", responses={403: {}, 409: {}, 503: {}})
async def totp_enroll(user: TotpUser, sm: Sm, box: Box, origin: From) -> TotpEnrolment:
    """A new authenticator secret, shown once. It stays unconfirmed until a code is checked."""
    try:
        async with sm.begin() as db:
            secret = await totp_db.enroll(db, box, user.id)
            await audit.record(
                db,
                actor_id=user.id,
                action="auth.totp_enroll",
                entity="user",
                entity_id=user.id,
                origin=origin,
            )
    except totp_db.AlreadyEnrolled:
        raise Problem(status.HTTP_409_CONFLICT, "Two-factor sign-in is already set up") from None
    uri = totp.provisioning_uri(secret, user.email, get_settings().totp_issuer)
    return TotpEnrolment(secret=secret, otpauth_uri=uri)


@router.post("/totp/confirm", responses={400: {}, 403: {}, 409: {}, 503: {}})
async def totp_confirm(
    body: TotpConfirm,
    request: Request,
    user: TotpUser,
    sm: Sm,
    box: Box,
    origin: From,
    now: Annotated[datetime, Depends(get_now)],
) -> RecoveryCodes:
    """Check the first code. Returns the 8 one-time recovery codes, shown only this once."""
    try:
        async with sm.begin() as db:
            codes = await totp_db.confirm(db, box, user.id, body.code, now)
            # The code was just proved, so this session has done the second step as well.
            await totp_db.mark_session_verified(
                db, hash_token(request.cookies[SESSION_COOKIE]), now
            )
            await audit.record(
                db,
                actor_id=user.id,
                action="auth.totp_confirm",
                entity="user",
                entity_id=user.id,
                before={"id": user.id, "totp_confirmed_at": None},
                after={"id": user.id, "totp_confirmed_at": now},
                origin=origin,
            )
    except totp_db.AlreadyEnrolled:
        raise Problem(status.HTTP_409_CONFLICT, "Two-factor sign-in is already set up") from None
    except totp_db.NotEnrolling:
        raise Problem(status.HTTP_409_CONFLICT, "Start set-up first") from None
    except totp_db.WrongCode:
        raise Problem(status.HTTP_400_BAD_REQUEST, "That code is not right") from None
    return RecoveryCodes(recovery_codes=codes)


class SecondStep(BaseModel):
    code: str = Field(min_length=6, max_length=20)


_WRONG_CODE = "That code is not right"


@router.post(
    "/totp/verify",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={401: {}, 403: {}, 409: {}, 429: {}, 503: {}},
)
async def totp_verify(
    body: SecondStep,
    request: Request,
    user: TotpUser,
    service: Annotated[AuthService, Depends(get_auth_service)],
    sm: Sm,
    box: Box,
    origin: From,
    now: Annotated[datetime, Depends(get_now)],
) -> Response:
    """The second sign-in step: a code from the authenticator app, or a recovery code.

    Wrong codes are counted apart from password failures; after 5 the step is refused, and the
    refusal looks like any wrong code. A TOTP code or a recovery code works once."""
    if user.mfa_verified:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    ip, agent = origin.ip, origin.user_agent
    try:
        if await service.second_step_locked(user.email, ip):
            await service.refuse_second_step(user.email, ip, user_id=user.id, user_agent=agent)
            raise Problem(status.HTTP_401_UNAUTHORIZED, _WRONG_CODE)
    except TooManyAttempts as too_many:
        await service.refuse_second_step(user.email, ip, user_id=user.id, user_agent=agent)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many sign-in attempts",
            headers={"Retry-After": str(too_many.retry_after)},
        ) from too_many
    try:
        async with sm.begin() as db:
            accepted = await totp_db.verify_second_step(db, box, user.id, body.code, now)
            if accepted:
                await totp_db.mark_session_verified(
                    db, hash_token(request.cookies[SESSION_COOKIE]), now
                )
    except totp_db.NotEnrolled:
        raise Problem(status.HTTP_409_CONFLICT, "Set up two-factor sign-in first") from None
    await service.record_second_step(
        user.email, ip, succeeded=accepted, user_id=user.id, user_agent=agent
    )
    if not accepted:
        raise Problem(status.HTTP_401_UNAUTHORIZED, _WRONG_CODE)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
