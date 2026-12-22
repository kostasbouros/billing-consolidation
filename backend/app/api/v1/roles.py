"""Roles and permissions, read-only (phase-5 spec). Grants change only by the seed."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.auth.deps import require
from app.db.models import Permission, Role
from app.db.models.core import role_permission

router = APIRouter(tags=["roles"], dependencies=[Depends(require("roles:read"))])
Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]


class RoleOut(BaseModel):
    code: str
    name: str
    permissions: list[str]


class PermissionOut(BaseModel):
    code: str
    description: str


@router.get("/roles")
async def list_roles(sm: Sm) -> list[RoleOut]:
    async with sm() as db:
        roles = list(await db.scalars(select(Role).order_by(Role.code)))
        rows = await db.execute(
            select(role_permission.c.role_id, Permission.code)
            .join(Permission, Permission.id == role_permission.c.permission_id)
            .order_by(Permission.code)
        )
    held: dict[int, list[str]] = {r.id: [] for r in roles}
    for role_id, code in rows:
        held[role_id].append(code)
    return [RoleOut(code=r.code, name=r.name, permissions=held[r.id]) for r in roles]


@router.get("/permissions")
async def list_permissions(sm: Sm) -> list[PermissionOut]:
    async with sm() as db:
        rows = await db.scalars(select(Permission).order_by(Permission.code))
        return [PermissionOut(code=p.code, description=p.description) for p in rows]
