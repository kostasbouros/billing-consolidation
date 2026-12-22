"""Dashboards (plan 6.6, ADR 0006, phase-6 spec).

A dashboard the user can't see answers 404, never 403. Saves need If-Match with the ETag (428
if missing, 412 if stale). Saving the system default without dashboards:edit_default creates the
user's personal copy, which then stands in for the default; "reset" deletes it. Every change is
audited in the same transaction.
"""

from typing import Annotated, Any, Self

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.catalogue import UnknownWidget, validate_widget
from app.db import audit
from app.db import dashboards as repo
from app.db.models import Dashboard

router = APIRouter(prefix="/dashboards", tags=["dashboards"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("dashboards:read"))]
Creator = Annotated[User, Depends(require("dashboards:create"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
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
    def _known_and_valid(self) -> Self:
        try:
            validate_widget(self.type, self.version, self.config)
        except UnknownWidget:
            raise ValueError(f"unknown widget type {self.type} v{self.version}") from None
        return self


class Layout(BaseModel):
    widgets: list[Widget] = Field(max_length=50)

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        if len({w.id for w in self.widgets}) != len(self.widgets):
            raise ValueError("widget ids must be unique")
        return self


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
    )


def _answer(response: Response, user: User, d: Dashboard) -> DashboardOut:
    response.headers["ETag"] = repo.etag(d)
    return DashboardOut.of(user, d)


@router.get("")
async def list_dashboards(sm: Sm, user: Reader) -> list[DashboardSummary]:
    async with sm() as db:
        return [_summary(user, d) for d, _ in await repo.visible(db, user)]


@router.post("", status_code=status.HTTP_201_CREATED, responses={422: {}})
async def create_dashboard(
    body: DashboardIn, sm: Sm, user: Creator, origin: Origin, response: Response
) -> DashboardOut:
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
