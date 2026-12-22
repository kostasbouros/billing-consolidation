"""Settings (phase-5 spec): read with settings:read, change with settings:edit.

Every change needs If-Match with the setting's current ETag (412 if stale, 428 if missing), a
value of the right type and range (422), and leaves an audit row with before and after.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Path, Response, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, settings
from app.db.models import Setting
from app.settings_catalog import CATALOGUE, InvalidSetting, validate

router = APIRouter(prefix="/settings", tags=["settings"])
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Key = Annotated[str, Path(max_length=100)]


class SettingOut(BaseModel):
    key: str
    value: Any
    description: str
    minimum: int | float
    maximum: int | float
    decimals: int
    etag: str

    @classmethod
    def of(cls, row: Setting) -> "SettingOut":
        spec = CATALOGUE[row.key]
        return cls(
            key=row.key,
            value=row.value,
            description=row.description,
            minimum=spec.minimum,
            maximum=spec.maximum,
            decimals=spec.decimals,
            etag=settings.etag(row),
        )


class SettingIn(BaseModel):
    value: Any


def _not_found(key: str) -> Problem:
    return Problem(status.HTTP_404_NOT_FOUND, f"No setting {key!r}")


@router.get("", dependencies=[Depends(require("settings:read"))])
async def list_settings(sm: Sm) -> list[SettingOut]:
    async with sm() as db:
        return [SettingOut.of(r) for r in await settings.all_settings(db) if r.key in CATALOGUE]


@router.get("/{key}", dependencies=[Depends(require("settings:read"))], responses={404: {}})
async def get_setting(key: Key, sm: Sm, response: Response) -> SettingOut:
    async with sm() as db:
        row = await settings.get(db, key)
    if row is None or key not in CATALOGUE:
        raise _not_found(key)
    out = SettingOut.of(row)
    response.headers["ETag"] = out.etag
    return out


@router.patch("/{key}", responses={404: {}, 412: {}, 422: {}, 428: {}})
async def change_setting(
    key: Key,
    body: SettingIn,
    sm: Sm,
    response: Response,
    user: Annotated[User, Depends(require("settings:edit"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    if_match: Annotated[str | None, Header()] = None,
) -> SettingOut:
    if key not in CATALOGUE:
        raise _not_found(key)
    try:
        value = validate(key, body.value)
    except InvalidSetting as exc:
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if if_match is None:
        raise Problem(
            status.HTTP_428_PRECONDITION_REQUIRED, "Send If-Match with the setting's ETag"
        )
    async with sm.begin() as db:
        row = await settings.get(db, key, for_update=True)
        if row is None:
            raise _not_found(key)
        if if_match != settings.etag(row):
            raise Problem(
                status.HTTP_412_PRECONDITION_FAILED,
                "The setting was changed by someone else; reload it and try again",
            )
        before = audit.snapshot(row)
        row.value = value
        await db.flush()
        await db.refresh(row)  # updated_at is set by the database
        await audit.record(
            db,
            actor_id=user.id,
            action="setting.update",
            entity="setting",
            entity_id=key,
            before=before,
            after=audit.snapshot(row),
            origin=origin,
        )
        out = SettingOut.of(row)
    response.headers["ETag"] = out.etag
    return out
