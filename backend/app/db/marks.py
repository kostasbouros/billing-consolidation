"""Products and statuses people set by hand on devices (migration 0016). Labels only: nothing that
counts devices reads them. Marks are appended and a device's newest one counts."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import exists, func, insert, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.db.cases import LIVE, CaseConflict, CaseInvalid
from app.db.connections import product_key, product_name
from app.db.models import (
    AppUser,
    AxAgreementLine,
    CaseEvent,
    DeviceMark,
    DeviceMarkBatch,
    DeviceResult,
    ImportBatch,
    ReviewCase,
)


@dataclass(frozen=True, slots=True)
class Mark:
    product: str | None
    status: str | None
    note: str | None
    by: str | None
    at: datetime


async def products(db: AsyncSession) -> list[str]:
    """The products of the confirmed AX files, each once, in its most common spelling."""
    a = AxAgreementLine
    key = product_key(a.product)
    rows = await db.execute(
        select(key, func.mode().within_group(product_name(a.product)))
        .join(ImportBatch, ImportBatch.id == a.batch_id)
        .where(ImportBatch.source_type == "ax", ImportBatch.status == "ready", key != "")
        .group_by(key)
        .order_by(key)
    )
    return [name for _, name in rows]


async def current(db: AsyncSession, device_keys: Collection[str]) -> dict[str, Mark]:
    """The mark that counts for each of the devices that has one."""
    if not device_keys:
        return {}
    m = DeviceMark
    rows = await db.execute(
        select(m, AppUser.display_name)
        .ext(distinct_on(m.device_key))
        .join(DeviceMarkBatch, DeviceMarkBatch.id == m.batch_id)
        .outerjoin(AppUser, AppUser.id == DeviceMarkBatch.created_by)
        .where(m.device_key == func.any(list(device_keys)))
        .order_by(m.device_key, m.id.desc())
    )
    return {
        d.device_key: Mark(d.product, d.status, d.note, name, d.created_at)
        for d, name in rows
        if d.product or d.status
    }


async def _resolve_cases(
    db: AsyncSession, device_keys: list[str], code: str, actor_id: int
) -> dict[str, tuple[int, str]]:
    """Resolve the devices' live cases; each one's id and state before, by device."""
    rows = await db.execute(
        select(ReviewCase.subject_key, ReviewCase.id, ReviewCase.state)
        .where(
            ReviewCase.subject_type == "device",
            ReviewCase.subject_key == func.any(device_keys),
            ReviewCase.state.in_(LIVE),
        )
        .order_by(ReviewCase.id)
        .with_for_update()
    )
    found = {key: (case_id, state) for key, case_id, state in rows}
    if found:
        ids = [case_id for case_id, _ in found.values()]
        await db.execute(
            update(ReviewCase)
            .where(ReviewCase.id == func.any(ids))
            .values(state="resolved", resolution_code=code)
        )
        await db.execute(
            insert(CaseEvent),
            [
                {"case_id": i, "from_state": was, "to_state": "resolved", "actor_id": actor_id}
                for i, was in found.values()
            ],
        )
    return found


async def add(
    db: AsyncSession, device_keys: list[str], change: Mapping[str, str | None], actor_id: int
) -> tuple[int, int]:
    """Mark the devices; `change` holds the fields to set (None clears one), the others stay as
    they are. Returns the batch and how many cases it resolved."""
    d = DeviceResult.device_key
    known = set(await db.scalars(select(d).distinct().where(d == func.any(device_keys))))
    if len(known) != len(device_keys):
        raise CaseInvalid("One or more devices do not exist")
    product = change.get("product")
    if product is not None and product not in await products(db):
        raise CaseInvalid("That product is in no confirmed agreements file")
    status = change.get("status")
    cases = {} if status is None else await _resolve_cases(db, device_keys, status, actor_id)
    before = await current(db, device_keys)
    batch = DeviceMarkBatch(created_by=actor_id)
    db.add(batch)
    await db.flush()
    rows: list[dict[str, Any]] = []
    for key in device_keys:
        old = before.get(key)
        case_id, was = cases.get(key, (None, None))
        rows.append(
            {
                "batch_id": batch.id,
                "device_key": key,
                "product": old.product if old else None,
                "status": old.status if old else None,
                "note": old.note if old else None,
                "case_id": case_id,
                "case_was": was,
                **change,
            }
        )
    await db.execute(insert(DeviceMark), rows)
    return batch.id, len(cases)


async def undo(db: AsyncSession, batch_id: int, actor_id: int) -> tuple[int, int] | None:
    """Take one change back, with the cases it resolved. None: there is no such change.
    Refused when a device was marked again or a case was changed since."""
    batch = await db.scalar(
        select(DeviceMarkBatch).where(DeviceMarkBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        return None
    m, newer = DeviceMark, aliased(DeviceMark)
    again = exists().where(
        newer.device_key == m.device_key, newer.id > m.id, newer.batch_id != batch_id
    )
    if await db.scalar(select(m.id).where(m.batch_id == batch_id, again).limit(1)) is not None:
        raise CaseConflict("Some of these devices were marked again since")
    rows = (await db.execute(select(m.case_id, m.case_was).where(m.batch_id == batch_id))).all()
    was = {case_id: state for case_id, state in rows if case_id is not None and state is not None}
    cases = list(
        await db.scalars(
            select(ReviewCase)
            .where(ReviewCase.id == func.any(list(was)))
            .order_by(ReviewCase.id)
            .with_for_update()
        )
    )
    events = await db.execute(
        select(CaseEvent.case_id, func.max(CaseEvent.at))
        .where(CaseEvent.case_id == func.any(list(was)))
        .group_by(CaseEvent.case_id)
    )
    last = {case_id: at for case_id, at in events}
    for case in cases:
        if case.state != "resolved" or last[case.id] > batch.created_at:
            raise CaseConflict("Some of these cases were changed since")
        case.state, case.resolution_code = was[case.id], None
        db.add(
            CaseEvent(
                case_id=case.id, from_state="resolved", to_state=case.state, actor_id=actor_id
            )
        )
    try:
        await db.flush()
    except IntegrityError:  # a later month opened a new case for one of the devices
        raise CaseConflict("Some of these devices have a new open case") from None
    await db.execute(sql_delete(DeviceMarkBatch).where(DeviceMarkBatch.id == batch_id))
    return len(rows), len(cases)


async def purge(db: AsyncSession, before: date) -> int:
    """Delete the marks set before `before` on devices that are in no run any more, and the changes
    left empty. A newer mark stays: its month may have been removed to be loaded again."""
    m = DeviceMark
    gone = await db.execute(
        sql_delete(m)
        .where(m.created_at < before, ~exists().where(DeviceResult.device_key == m.device_key))
        .returning(m.id)
    )
    count = len(gone.all())
    await db.execute(
        sql_delete(DeviceMarkBatch).where(~exists().where(m.batch_id == DeviceMarkBatch.id))
    )
    return count
