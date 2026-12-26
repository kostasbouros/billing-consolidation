"""3DTracking distributors (ADR 0017): the list that a file's distributor is chosen from."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit
from app.db import distributors as repo
from app.db.models import Distributor

router = APIRouter(prefix="/distributors", tags=["distributors"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Editor = Annotated[User, Depends(require("distributors:edit"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
TAKEN = {"description": "Another distributor has this name"}


class DistributorIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    region: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = Field(
        default=None,
        description="What rules test for its devices. Not sent: stays as it is; null: none",
    )

    def set_region(self, row: Distributor) -> bool:
        """Returns whether it changed."""
        if "region" not in self.model_fields_set:
            return False
        before, row.region = row.region, " ".join((self.region or "").split()) or None
        return row.region != before


class DistributorOut(BaseModel):
    id: int
    name: str
    region: str | None
    removed: bool = Field(description="No longer offered; files and past months keep it")

    @classmethod
    def of(cls, d: Distributor) -> "DistributorOut":
        return cls(id=d.id, name=d.name, region=d.region, removed=d.removed_at is not None)


class DistributorRemoved(BaseModel):
    kept: bool = Field(description="Hidden and not deleted, because a file or a run names it")


async def _offered(db: AsyncSession, distributor_id: int) -> Distributor:
    row = await repo.offered(db, distributor_id)
    if row is None:
        raise Problem(status.HTTP_404_NOT_FOUND, "Distributor not found")
    return row


def _taken() -> Problem:
    return Problem(status.HTTP_409_CONFLICT, "Another distributor has this name")


@router.get("", dependencies=[Depends(require("runs:read"))])
async def list_distributors(sm: Sm) -> list[DistributorOut]:
    async with sm() as db:
        return [DistributorOut.of(d) for d in await repo.every(db)]


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: TAKEN})
async def add_distributor(
    body: DistributorIn, sm: Sm, user: Editor, origin: Origin
) -> DistributorOut:
    """Adding a removed distributor's name brings it back, with its files, months and region."""
    async with sm.begin() as db:
        try:
            row, restored = await repo.add(db, body.name)
        except repo.NameTaken:
            raise _taken() from None
        body.set_region(row)
        await audit.record(
            db,
            actor_id=user.id,
            action="distributor.restore" if restored else "distributor.create",
            entity="distributor",
            entity_id=row.id,
            after=audit.snapshot(row),
            origin=origin,
        )
        return DistributorOut.of(row)


@router.patch("/{distributor_id}", responses={404: {}, 409: TAKEN})
async def rename_distributor(
    distributor_id: int, body: DistributorIn, sm: Sm, user: Editor, origin: Origin
) -> DistributorOut:
    """A new name shows everywhere, past months included; a new region counts from the next run."""
    async with sm.begin() as db:
        row = await _offered(db, distributor_id)
        old_name = row.name
        try:
            await repo.rename(db, row, body.name)
        except repo.NameTaken:
            raise _taken() from None
        moved = body.set_region(row)
        actions = ["distributor.rename"] if row.name != old_name or not moved else []
        for action in [*actions, *(["distributor.region"] if moved else [])]:
            await audit.record(
                db,
                actor_id=user.id,
                action=action,
                entity="distributor",
                entity_id=row.id,
                after=audit.snapshot(row),
                origin=origin,
            )
        return DistributorOut.of(row)


@router.delete("/{distributor_id}", responses={404: {}})
async def remove_distributor(
    distributor_id: int,
    sm: Sm,
    user: Editor,
    origin: Origin,
    now: Annotated[datetime, Depends(get_now)],
) -> DistributorRemoved:
    async with sm.begin() as db:
        row = await _offered(db, distributor_id)
        before = audit.snapshot(row)
        kept = await repo.remove(db, row, now)
        await audit.record(
            db,
            actor_id=user.id,
            action="distributor.remove",
            entity="distributor",
            entity_id=distributor_id,
            before=before,
            origin=origin,
        )
        return DistributorRemoved(kept=kept)
