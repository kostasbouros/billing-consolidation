"""Dashboards and their shares (plan 6.6, ADR 0006, phase-6 spec).

A user sees their own dashboards, those shared with them or one of their current roles, and the
system default, or their personal copy of it in its place, and the ready-made team dashboards.
Anything else is 'not visible' and the API answers 404, so its existence isn't revealed.
"""

import hashlib
from typing import Any, Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.db.models import AppUser, Dashboard, DashboardShare, Role

Kind = Literal["own", "shared", "default", "team"]


def _shared_with(user: User) -> Any:
    roles = select(Role.id).where(Role.code.in_(user.roles))
    return select(DashboardShare.dashboard_id).where(
        or_(DashboardShare.grantee_user_id == user.id, DashboardShare.grantee_role_id.in_(roles))
    )


def kind_of(user: User, d: Dashboard) -> Kind:
    if d.is_system_default or d.is_default_copy:
        return "default"
    if d.team is not None:
        return "team"
    return "own" if d.owner_id == user.id else "shared"


async def personal_copy(db: AsyncSession, user: User) -> Dashboard | None:
    return await db.scalar(
        select(Dashboard).where(Dashboard.owner_id == user.id, Dashboard.is_default_copy)
    )


async def visible(db: AsyncSession, user: User) -> list[tuple[Dashboard, Kind]]:
    """Own, shared, team and default (the user's copy replaces the system default), by name."""
    copy = await personal_copy(db, user)
    rows = await db.scalars(
        select(Dashboard)
        .where(
            or_(
                Dashboard.owner_id == user.id,
                Dashboard.id.in_(_shared_with(user)),
                Dashboard.is_system_default,
                Dashboard.team.is_not(None),
            )
        )
        .order_by(Dashboard.name, Dashboard.id)
    )
    out = []
    for d in rows:
        if d.is_system_default and copy is not None:
            continue
        out.append((d, kind_of(user, d)))
    return out


async def get_visible(
    db: AsyncSession, user: User, dashboard_id: int, *, for_update: bool = False
) -> Dashboard | None:
    """The dashboard if the user may see it, else None. The system default stays reachable by
    its id even when the user has a copy."""
    query = select(Dashboard).where(
        Dashboard.id == dashboard_id,
        or_(
            Dashboard.owner_id == user.id,
            Dashboard.id.in_(_shared_with(user)),
            Dashboard.is_system_default,
            Dashboard.team.is_not(None),
        ),
    )
    if for_update:
        query = query.with_for_update()
    found: Dashboard | None = await db.scalar(query)
    return found


def can_edit(user: User, d: Dashboard) -> bool:
    if d.is_system_default:
        return "dashboards:edit_default" in user.permissions
    return d.owner_id == user.id and "dashboards:create" in user.permissions


def etag(d: Dashboard) -> str:
    """Changes on every write (updated_at is set by the database)."""
    seen = f"{d.id}:{d.updated_at.isoformat()}"
    return '"' + hashlib.sha256(seen.encode()).hexdigest()[:20] + '"'


async def grantees(
    db: AsyncSession, user: User
) -> tuple[list[tuple[int, str]], list[tuple[str, str]]]:
    """Who a dashboard can be shared with: the other active users (id and name, no e-mail) by
    name, and every role by name."""
    people = await db.execute(
        select(AppUser.id, AppUser.display_name)
        .where(AppUser.is_active.is_(True), AppUser.id != user.id)
        .order_by(AppUser.display_name, AppUser.id)
    )
    roles = await db.execute(select(Role.code, Role.name).order_by(Role.name))
    return [(i, n) for i, n in people], [(c, n) for c, n in roles]


async def role_id(db: AsyncSession, code: str) -> int | None:
    found: int | None = await db.scalar(select(Role.id).where(Role.code == code))
    return found


async def user_exists(db: AsyncSession, user_id: int | None) -> bool:
    return user_id is not None and await db.get(AppUser, user_id) is not None


async def share_exists(
    db: AsyncSession, dashboard_id: int, user_id: int | None, role: int | None
) -> bool:
    found = await db.scalar(
        select(DashboardShare.id).where(
            DashboardShare.dashboard_id == dashboard_id,
            DashboardShare.grantee_user_id.is_(None)
            if user_id is None
            else DashboardShare.grantee_user_id == user_id,
            DashboardShare.grantee_role_id.is_(None)
            if role is None
            else DashboardShare.grantee_role_id == role,
        )
    )
    return found is not None


async def shares(db: AsyncSession, dashboard_id: int) -> list[dict[str, Any]]:
    rows = await db.execute(
        select(
            DashboardShare.id,
            DashboardShare.grantee_user_id,
            Role.code.label("grantee_role"),
            DashboardShare.granted_at,
        )
        .outerjoin(Role, Role.id == DashboardShare.grantee_role_id)
        .where(DashboardShare.dashboard_id == dashboard_id)
        .order_by(DashboardShare.id)
    )
    return [dict(r._mapping) for r in rows]
