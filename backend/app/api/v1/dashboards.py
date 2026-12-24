"""Dashboards (plan 6.6, ADR 0006, phase-6 spec).

A dashboard the user can't see answers 404, never 403. Saves need If-Match with the ETag (428
if missing, 412 if stale). Saving the system default without dashboards:edit_default creates the
user's personal copy, which then stands in for the default; "reset" deletes it. Every change is
audited in the same transaction.
"""

from datetime import datetime
from typing import Annotated, Any, Self

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_builder_enabled, get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.catalogue import MEASURE, UnknownWidget, validate_widget
from app.db import audit
from app.db import dashboards as repo
from app.db.models import Dashboard, DashboardShare

router = APIRouter(prefix="/dashboards", tags=["dashboards"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("dashboards:read"))]
Creator = Annotated[User, Depends(require("dashboards:create"))]
Sharer = Annotated[User, Depends(require("dashboards:share"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
Builder = Annotated[bool, Depends(get_builder_enabled)]
IfMatch = Annotated[str | None, Header()]
NOT_FOUND = Problem(status.HTTP_404_NOT_FOUND, "No such dashboard")


class Widget(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    type: str
    version: int
    config: dict[str, Any] = {}
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(ge=1, le=12)
    h: int = Field(ge=1, le=24)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        try:
            validate_widget(self.type, self.version, self.config)
        except UnknownWidget:
            pass  # a retired one may stay where it is: _only_known decides, with the stored layout
        return self

    def known(self, builder: bool) -> bool:
        if self.type == MEASURE and not builder:
            return False
        try:
            validate_widget(self.type, self.version, self.config)
        except UnknownWidget:
            return False
        return True


class Layout(BaseModel):
    widgets: list[Widget] = Field(max_length=50)

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        if len({w.id for w in self.widgets}) != len(self.widgets):
            raise ValueError("widget ids must be unique")
        return self


def _only_known(layout: Layout, stored: dict[str, Any], builder: bool) -> None:
    """Refuses a widget the portal no longer has, unless the dashboard already holds it with these
    settings: one retired widget must not stop its owner from saving the rest."""
    held = {w["id"]: (w["type"], w["version"], w["config"]) for w in stored.get("widgets", [])}
    for w in layout.widgets:
        if not w.known(builder) and held.get(w.id) != (w.type, w.version, w.config):
            raise Problem(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown widget {w.type} v{w.version}"
            )


Name = Annotated[str, Field(min_length=1, max_length=100)]


class DashboardIn(BaseModel):
    name: Name
    layout: Layout


class DashboardPatch(BaseModel):
    name: Name | None = None
    layout: Layout | None = None


class DashboardSummary(BaseModel):
    id: int
    name: str
    kind: repo.Kind
    owner_id: int | None
    editable: bool
    team: str | None  # a ready-made dashboard: the web app shows its name in both languages


class DashboardOut(DashboardSummary):
    layout: dict[str, Any]  # as stored: a retired widget type is returned, not refused
    schema_version: int

    @classmethod
    def of(cls, user: User, d: Dashboard) -> "DashboardOut":
        return cls(
            **_summary(user, d).model_dump(), layout=d.layout, schema_version=d.schema_version
        )


def _editable(user: User, d: Dashboard) -> bool:
    """Whether a save from this user goes through (onto the row or, for the default, their copy)."""
    if d.is_system_default and "dashboards:edit_default" not in user.permissions:
        return "dashboards:create" in user.permissions
    return repo.can_edit(user, d)


def _summary(user: User, d: Dashboard) -> DashboardSummary:
    return DashboardSummary(
        id=d.id,
        name=d.name,
        kind=repo.kind_of(user, d),
        owner_id=d.owner_id,
        editable=_editable(user, d),
        team=d.team,
    )


def _answer(response: Response, user: User, d: Dashboard) -> DashboardOut:
    response.headers["ETag"] = repo.etag(d)
    return DashboardOut.of(user, d)


@router.get("")
async def list_dashboards(sm: Sm, user: Reader) -> list[DashboardSummary]:
    async with sm() as db:
        return [_summary(user, d) for d, _ in await repo.visible(db, user)]


class Grantee(BaseModel):
    id: int
    display_name: str


class GranteeRole(BaseModel):
    code: str
    name: str


class GranteesOut(BaseModel):
    users: list[Grantee]
    roles: list[GranteeRole]


# Declared before /{dashboard_id}, so "grantees" is not read as an id.
@router.get("/grantees")
async def list_grantees(sm: Sm, user: Sharer) -> GranteesOut:
    """Who the caller can share a dashboard with: names only, so any owner can pick a person."""
    async with sm() as db:
        people, roles = await repo.grantees(db, user)
    return GranteesOut(
        users=[Grantee(id=i, display_name=n) for i, n in people],
        roles=[GranteeRole(code=c, name=n) for c, n in roles],
    )


@router.post("", status_code=status.HTTP_201_CREATED, responses={422: {}})
async def create_dashboard(
    body: DashboardIn,
    sm: Sm,
    user: Creator,
    origin: Origin,
    builder: Builder,
    response: Response,
) -> DashboardOut:
    _only_known(body.layout, {}, builder)
    async with sm.begin() as db:
        d = Dashboard(owner_id=user.id, name=body.name, layout=body.layout.model_dump())
        db.add(d)
        await db.flush()
        await db.refresh(d)
        await _audit(db, user, "dashboard.create", d, None, origin)
    return _answer(response, user, d)


@router.get("/{dashboard_id}", responses={404: {}})
async def get_dashboard(
    dashboard_id: int, sm: Sm, user: Reader, response: Response
) -> DashboardOut:
    async with sm() as db:
        d = await repo.get_visible(db, user, dashboard_id)
    if d is None:
        raise NOT_FOUND
    return _answer(response, user, d)


@router.patch("/{dashboard_id}", responses={403: {}, 404: {}, 409: {}, 412: {}, 422: {}, 428: {}})
async def save_dashboard(
    dashboard_id: int,
    body: DashboardPatch,
    sm: Sm,
    user: Reader,
    origin: Origin,
    builder: Builder,
    response: Response,
    if_match: IfMatch = None,
) -> DashboardOut:
    async with sm.begin() as db:
        d = await repo.get_visible(db, user, dashboard_id, for_update=True)
        if d is None:
            raise NOT_FOUND
        if if_match is None:
            raise Problem(
                status.HTTP_428_PRECONDITION_REQUIRED, "Send If-Match with the dashboard's ETag"
            )
        if not _editable(user, d):
            raise Problem(status.HTTP_403_FORBIDDEN, "You can't change this dashboard")
        if if_match != repo.etag(d):
            raise Problem(
                status.HTTP_412_PRECONDITION_FAILED,
                "The dashboard was changed by someone else; reload it and try again",
            )
        if body.layout is not None:
            _only_known(body.layout, d.layout, builder)
        layout = body.layout.model_dump() if body.layout is not None else None
        if d.is_system_default and not repo.can_edit(user, d):
            if await repo.personal_copy(db, user) is not None:
                raise Problem(
                    status.HTTP_409_CONFLICT, "You already have your own copy of the default"
                )
            copy = Dashboard(
                owner_id=user.id,
                name=body.name or d.name,
                layout=layout if layout is not None else d.layout,
                is_default_copy=True,
            )
            db.add(copy)
            await db.flush()
            await db.refresh(copy)
            await _audit(db, user, "dashboard.create", copy, None, origin)
            return _answer(response, user, copy)
        before = audit.snapshot(d)
        if body.name is not None:
            d.name = body.name
        if layout is not None:
            d.layout = layout
        await db.flush()
        await db.refresh(d)
        await _audit(db, user, "dashboard.update", d, before, origin)
    return _answer(response, user, d)


@router.delete(
    "/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT, responses={403: {}, 404: {}}
)
async def delete_dashboard(dashboard_id: int, sm: Sm, user: Reader, origin: Origin) -> None:
    async with sm.begin() as db:
        d = await repo.get_visible(db, user, dashboard_id, for_update=True)
        if d is None:
            raise NOT_FOUND
        if d.is_system_default or not repo.can_edit(user, d):
            raise Problem(status.HTTP_403_FORBIDDEN, "You can't delete this dashboard")
        before = audit.snapshot(d)
        await db.delete(d)
        await audit.record(
            db,
            actor_id=user.id,
            action="dashboard.delete",
            entity="dashboard",
            entity_id=d.id,
            before=before,
            origin=origin,
        )


async def _audit(
    db: AsyncSession,
    user: User,
    action: str,
    d: Dashboard,
    before: dict[str, Any] | None,
    origin: audit.Origin,
) -> None:
    await audit.record(
        db,
        actor_id=user.id,
        action=action,
        entity="dashboard",
        entity_id=d.id,
        before=before,
        after=audit.snapshot(d),
        origin=origin,
    )


class CopyIn(BaseModel):
    name: Name | None = None


@router.post(
    "/{dashboard_id}/copy", status_code=status.HTTP_201_CREATED, responses={404: {}, 422: {}}
)
async def copy_dashboard(
    dashboard_id: int, body: CopyIn, sm: Sm, user: Creator, origin: Origin, response: Response
) -> DashboardOut:
    async with sm.begin() as db:
        source = await repo.get_visible(db, user, dashboard_id)
        if source is None:
            raise NOT_FOUND
        d = Dashboard(
            owner_id=user.id,
            name=body.name or f"{source.name} (copy)"[:100],
            layout=source.layout,
            schema_version=source.schema_version,
        )
        db.add(d)
        await db.flush()
        await db.refresh(d)
        await _audit(db, user, "dashboard.copy", d, None, origin)
    return _answer(response, user, d)


@router.post(
    "/{dashboard_id}/reset", status_code=status.HTTP_204_NO_CONTENT, responses={404: {}, 409: {}}
)
async def reset_dashboard(dashboard_id: int, sm: Sm, user: Reader, origin: Origin) -> None:
    """Drop the user's own copy of the default; the system default shows again."""
    async with sm.begin() as db:
        d = await repo.get_visible(db, user, dashboard_id)
        if d is None:
            raise NOT_FOUND
        # The list shows the user's copy in the default's place, so its id resets too.
        own_copy = d.is_default_copy and d.owner_id == user.id
        if not (d.is_system_default or own_copy):
            raise Problem(status.HTTP_409_CONFLICT, "Only the default dashboard can be reset")
        copy = await repo.personal_copy(db, user)
        if copy is None:
            return
        before = audit.snapshot(copy)
        await db.delete(copy)
        await audit.record(
            db,
            actor_id=user.id,
            action="dashboard.reset",
            entity="dashboard",
            entity_id=copy.id,
            before=before,
            origin=origin,
        )


class ShareIn(BaseModel):
    user_id: int | None = None
    role: str | None = Field(None, max_length=50)

    @model_validator(mode="after")
    def _one_grantee(self) -> Self:
        if (self.user_id is None) == (self.role is None):
            raise ValueError("name exactly one of user_id or role")
        return self


class ShareOut(BaseModel):
    id: int
    grantee_user_id: int | None
    grantee_role: str | None
    granted_at: datetime


async def _owned(db: AsyncSession, user: User, dashboard_id: int) -> Dashboard:
    """The dashboard if the user owns it: 404 if they can't see it, 403 if it isn't theirs."""
    d = await repo.get_visible(db, user, dashboard_id)
    if d is None:
        raise NOT_FOUND
    if d.owner_id != user.id or d.is_system_default:
        raise Problem(status.HTTP_403_FORBIDDEN, "Only the owner manages a dashboard's shares")
    return d


@router.get("/{dashboard_id}/shares", responses={403: {}, 404: {}})
async def list_shares(dashboard_id: int, sm: Sm, user: Sharer) -> list[ShareOut]:
    async with sm() as db:
        await _owned(db, user, dashboard_id)
        return [ShareOut(**s) for s in await repo.shares(db, dashboard_id)]


@router.post(
    "/{dashboard_id}/shares",
    status_code=status.HTTP_201_CREATED,
    responses={403: {}, 404: {}, 409: {}, 422: {}},
)
async def add_share(
    dashboard_id: int, body: ShareIn, sm: Sm, user: Sharer, origin: Origin
) -> ShareOut:
    async with sm.begin() as db:
        seen = await repo.get_visible(db, user, dashboard_id)
        if seen is not None and (seen.is_system_default or seen.is_default_copy):
            raise Problem(status.HTTP_409_CONFLICT, "Copy it first: a default can't be shared")
        await _owned(db, user, dashboard_id)
        role_id = None
        if body.role is not None:
            role_id = await repo.role_id(db, body.role)
            if role_id is None:
                raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such role")
        elif not await repo.user_exists(db, body.user_id):
            raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such user")
        if await repo.share_exists(db, dashboard_id, body.user_id, role_id):
            raise Problem(status.HTTP_409_CONFLICT, "Already shared with them")
        share = DashboardShare(
            dashboard_id=dashboard_id,
            grantee_user_id=body.user_id,
            grantee_role_id=role_id,
            granted_by=user.id,
        )
        db.add(share)
        await db.flush()
        await db.refresh(share)
        await audit.record(
            db,
            actor_id=user.id,
            action="dashboard_share.create",
            entity="dashboard_share",
            entity_id=share.id,
            after=audit.snapshot(share),
            origin=origin,
        )
    return ShareOut(
        id=share.id,
        grantee_user_id=share.grantee_user_id,
        grantee_role=body.role,
        granted_at=share.granted_at,
    )


@router.delete(
    "/{dashboard_id}/shares/{share_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={403: {}, 404: {}},
)
async def remove_share(
    dashboard_id: int, share_id: int, sm: Sm, user: Sharer, origin: Origin
) -> None:
    async with sm.begin() as db:
        await _owned(db, user, dashboard_id)
        share = await db.get(DashboardShare, share_id)
        if share is None or share.dashboard_id != dashboard_id:
            raise Problem(status.HTTP_404_NOT_FOUND, "No such share")
        before = audit.snapshot(share)
        await db.delete(share)
        await audit.record(
            db,
            actor_id=user.id,
            action="dashboard_share.delete",
            entity="dashboard_share",
            entity_id=share_id,
            before=before,
            origin=origin,
        )
