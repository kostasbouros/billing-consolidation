"""The names of the categories users made (ADR 0016), for every screen that shows a device's
category. They are changed with the rules, on /rules."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.auth.deps import require
from app.db import rules as repo
from app.db.reference import categories_of

router = APIRouter(prefix="/rule-categories", tags=["rules"])


class KnownCategoryOut(BaseModel):
    key: str
    name_el: str
    name_en: str
    in_use: bool  # the latest version of the rules lists it


@router.get("", dependencies=[Depends(require("runs:read"))])
async def list_rule_categories(
    sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)],
) -> list[KnownCategoryOut]:
    """Every category ever saved: a past month may still show one that was deleted."""
    async with sm() as db:
        latest = await repo.get_version(db, None)
        listed = [] if latest is None else await categories_of(db, latest.id)
        known = await repo.all_categories(db)
    in_use = {c.key for c in listed}
    return [
        KnownCategoryOut(key=c.key, name_el=c.name_el, name_en=c.name_en, in_use=c.key in in_use)
        for c in known
    ]
