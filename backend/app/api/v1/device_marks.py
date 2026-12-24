"""Set a product, a status or both on many devices at once, and take it back. Labels only: no
figure changes. A status also resolves the devices' open cases. All or nothing."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_origin, get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, marks
from app.db.cases import CaseConflict, CaseInvalid

router = APIRouter(prefix="/device-marks", tags=["device-marks"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Worker = Annotated[User, Depends(require("cases:work"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
MARK_MAX = 5000
DeviceKey = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class MarkIn(BaseModel):
    """Only the fields sent change; null clears one."""

    device_keys: list[DeviceKey] = Field(min_length=1, max_length=MARK_MAX)
    product: str | None = Field(default=None, min_length=1, max_length=200)
    status: Literal["billed_in_ax", "not_billable", "terminated", "duplicate", "other"] | None = (
        None
    )
    note: str | None = Field(default=None, min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _something_to_do(self) -> "MarkIn":
        if not self.model_fields_set & {"product", "status"}:
            raise ValueError("send a product, a status, or both")
        return self


class MarkedOut(BaseModel):
    batch_id: int
    devices: int
    cases: int = Field(description="Open cases this resolved")


class UndoneOut(BaseModel):
    devices: int
    cases: int = Field(description="Cases opened again")


@router.get("/products")
async def mark_products(sm: Sm, _: Worker) -> list[str]:
    """The products to choose from: those in the confirmed AX files."""
    async with sm() as db:
        return await marks.products(db)


@router.post("", status_code=status.HTTP_201_CREATED, responses={422: {}})
async def mark_devices(body: MarkIn, sm: Sm, user: Worker, origin: Origin) -> MarkedOut:
    keys = sorted(set(body.device_keys))
    change = body.model_dump(exclude={"device_keys"}, exclude_unset=True)
    async with sm.begin() as db:
        try:
            batch_id, cases = await marks.add(db, keys, change, user.id)
        except CaseInvalid as exc:
            raise Problem(422, str(exc)) from None
        await audit.record(
            db,
            actor_id=user.id,
            action="device.mark",
            entity="device_mark",
            entity_id=batch_id,
            after={**change, "devices": len(keys), "cases": cases},
            origin=origin,
        )
    return MarkedOut(batch_id=batch_id, devices=len(keys), cases=cases)


@router.post("/{batch_id}/undo", responses={404: {}, 409: {}})
async def undo_marks(batch_id: int, sm: Sm, user: Worker, origin: Origin) -> UndoneOut:
    async with sm.begin() as db:
        try:
            done = await marks.undo(db, batch_id, user.id)
        except CaseConflict as exc:
            raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None
        if done is None:
            raise Problem(status.HTTP_404_NOT_FOUND, "No such change")
        devices, cases = done
        await audit.record(
            db,
            actor_id=user.id,
            action="device.mark_undo",
            entity="device_mark",
            entity_id=batch_id,
            after={"devices": devices, "cases": cases},
            origin=origin,
        )
    return UndoneOut(devices=devices, cases=cases)
