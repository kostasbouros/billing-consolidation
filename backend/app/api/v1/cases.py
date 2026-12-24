"""Review cases (plan 4.4 and 6.3, phase-7 spec).

Read with cases:read, change with cases:work. Every change writes a case_event when the state
moves and an audit row, in the same transaction. Audit rows never carry the subject key (an
IMEI for a device case) or note text. A bulk change is all or nothing.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import pages
from app.api.deps import get_now, get_origin, get_sm
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.api.v1.results import DeviceOut
from app.auth.deps import require
from app.auth.models import User
from app.db import audit, results
from app.db import cases as repo
from app.db.models import ReviewCase, ReviewCasePeriod

router = APIRouter(prefix="/cases", tags=["cases"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("cases:read"))]
Worker = Annotated[User, Depends(require("cases:work"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
State = Literal["open", "investigating", "resolved", "approved_exception"]
Code = Literal["billed_in_ax", "not_billable", "terminated", "duplicate", "other"]
SubjectType = Literal["device", "customer"]
NOT_FOUND = Problem(status.HTTP_404_NOT_FOUND, "No such case")
BULK_MAX = 500


class CaseOut(BaseModel):
    id: int
    subject_type: str
    subject_key: str
    opened_in_period: date
    state: str
    assignee_id: int | None
    assignee_name: str | None
    due_date: date | None
    resolution_code: str | None
    periods: list[date]
    waiting: list[date] = Field(
        description="Those of its months whose results were removed and not published again"
    )
    updated_at: datetime
    subject_name: str | None = Field(
        description="From the newest month's run: a device's 3DT company (else its AX customer);"
        " a customer's AX name (else its key, the 3DT company). Null if no run names it"
    )
    unit_name: str | None = Field(description="A device's 3DT unit name, else its AX vehicle")

    @classmethod
    def of(
        cls,
        c: ReviewCase,
        periods: list[date],
        waiting: list[date],
        assignee_name: str | None,
        ctx: repo.Context,
    ) -> "CaseOut":
        return cls(
            subject_name=ctx.name,
            unit_name=ctx.unit_name,
            id=c.id,
            subject_type=c.subject_type,
            subject_key=c.subject_key,
            opened_in_period=c.opened_in_period,
            state=c.state,
            assignee_id=c.assignee_id,
            assignee_name=assignee_name,
            due_date=c.due_date,
            resolution_code=c.resolution_code,
            periods=periods,
            waiting=waiting,
            updated_at=c.updated_at,
        )


class CasePeriodOut(BaseModel):
    period: date
    run_id: int | None = Field(description="Null: the run was removed; waiting for new data")
    outcome: str


class NoteOut(BaseModel):
    id: int
    author_id: int | None
    author_name: str | None
    body: str
    created_at: datetime


class EventOut(BaseModel):
    from_state: str | None
    to_state: str
    actor_id: int | None
    actor_name: str | None
    at: datetime


class CaseDetail(CaseOut):
    seen_in_period: date | None = Field(description="The month subject_name and device are from")
    device: DeviceOut | None = Field(
        description="A device case's row in that month's run, as the files described it"
    )
    history: list[CasePeriodOut]
    notes: list[NoteOut]
    events: list[EventOut]


class CaseIn(BaseModel):
    subject_type: SubjectType
    subject_key: str = Field(min_length=1, max_length=200)
    period: str = Field(pattern=PERIOD_PATTERN, examples=["2026-11"])


class CasePatch(BaseModel):
    """Only the fields sent change; send null to clear the assignee or the due date."""

    state: State | None = None
    resolution_code: Code | None = None
    assignee_id: int | None = None
    due_date: date | None = None


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class CaseBulkIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=BULK_MAX)
    state: State | None = None
    resolution_code: Code | None = None
    assignee_id: int | None = None

    @model_validator(mode="after")
    def _something_to_do(self) -> "CaseBulkIn":
        if self.state is None and "assignee_id" not in self.model_fields_set:
            raise ValueError("send a state, an assignee_id, or both")
        return self


class CaseBulkOut(BaseModel):
    updated: int


def _problem(exc: Exception) -> Problem:
    code = status.HTTP_409_CONFLICT if isinstance(exc, repo.CaseConflict) else 422
    return Problem(code, str(exc))


def _months(history: list[ReviewCasePeriod]) -> tuple[list[date], list[date]]:
    """The case's months, and those of them that wait for new data."""
    return [p.period for p in history], [p.period for p in history if p.run_id is None]


async def _out(db: AsyncSession, c: ReviewCase) -> CaseOut:
    history = await repo.case_periods(db, c.id)
    ctx = (await repo.contexts(db, [c]))[c.id]
    name = await repo.user_name(db, c.assignee_id)
    return CaseOut.of(c, *_months(history), name, ctx)


async def _detail(db: AsyncSession, c: ReviewCase) -> CaseDetail:
    history = await repo.case_periods(db, c.id)
    ctx = (await repo.contexts(db, [c]))[c.id]
    name = await repo.user_name(db, c.assignee_id)
    device = None
    if ctx.device is not None:
        (customer,) = await results.customer_names(db, [ctx.device])
        device = DeviceOut.of(ctx.device, customer)
    base = CaseOut.of(c, *_months(history), name, ctx)
    return CaseDetail(
        **base.model_dump(),
        seen_in_period=ctx.period,
        device=device,
        history=[
            CasePeriodOut(period=p.period, run_id=p.run_id, outcome=p.outcome) for p in history
        ],
        notes=[
            NoteOut(
                id=n.id,
                author_id=n.author_id,
                author_name=name,
                body=n.body,
                created_at=n.created_at,
            )
            for n, name in await repo.case_notes(db, c.id)
        ],
        events=[
            EventOut(
                from_state=e.from_state,
                to_state=e.to_state,
                actor_id=e.actor_id,
                actor_name=name,
                at=e.at,
            )
            for e, name in await repo.case_events(db, c.id)
        ],
    )


@router.get("")
async def list_cases(
    sm: Sm,
    _: Reader,
    now: Annotated[datetime, Depends(get_now)],
    state: State | None = None,
    only: Annotated[
        Literal["live", "overdue"] | None,
        Query(alias="list", description="Open or investigating; overdue: also past the due date"),
    ] = None,
    assignee_id: int | None = None,
    period: Annotated[str | None, Query(pattern=PERIOD_PATTERN)] = None,
    subject_type: SubjectType | None = None,
    subject_key: Annotated[str | None, Query(max_length=200)] = None,
    cursor: pages.Cursor = None,
    limit: pages.Limit = 200,
) -> pages.Page[CaseOut]:
    async with sm() as db:
        rows = await repo.list_cases(
            db,
            state=state,
            only=only,
            today=now.date(),
            assignee_id=assignee_id,
            period=None if period is None else first_day(period),
            subject_type=subject_type,
            subject_key=subject_key,
            after_id=pages.decode(cursor),
            limit=limit,
        )
        names = {i: await repo.user_name(db, i) for i in {c.assignee_id for c, *_ in rows} if i}
        ctx = await repo.contexts(db, [c for c, *_ in rows])
    items = [CaseOut.of(c, p, w, names.get(c.assignee_id or 0), ctx[c.id]) for c, p, w in rows]
    return pages.page(items, rows[-1][0].id if rows else None, limit)


@router.get("/{case_id}", responses={404: {}})
async def get_case(case_id: int, sm: Sm, _: Reader) -> CaseDetail:
    async with sm() as db:
        case = await repo.get_case(db, case_id)
        if case is None:
            raise NOT_FOUND
        return await _detail(db, case)


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: {}, 422: {}})
async def open_case(body: CaseIn, sm: Sm, user: Worker, origin: Origin) -> CaseOut:
    async with sm.begin() as db:
        try:
            case = await repo.open_case(
                db,
                subject_type=body.subject_type,
                subject_key=body.subject_key,
                period=first_day(body.period),
                actor_id=user.id,
            )
        except (repo.CaseConflict, repo.CaseInvalid) as exc:
            raise _problem(exc) from None
        await audit.record(
            db,
            actor_id=user.id,
            action="case.create",
            entity="case",
            entity_id=case.id,
            after=audit.snapshot(case),
            origin=origin,
        )
        return await _out(db, case)


@router.patch("/{case_id}", responses={404: {}, 409: {}, 422: {}})
async def change_case(
    case_id: int, body: CasePatch, sm: Sm, user: Worker, origin: Origin
) -> CaseOut:
    sent = body.model_fields_set
    async with sm.begin() as db:
        case = await repo.get_case(db, case_id, for_update=True)
        if case is None:
            raise NOT_FOUND
        before = audit.snapshot(case)
        try:
            if "assignee_id" in sent and body.assignee_id is not None:
                await repo.check_assignee(db, body.assignee_id)
            if body.state is not None:
                await repo.change_state(db, case, body.state, body.resolution_code, user.id)
            elif body.resolution_code is not None:
                raise repo.CaseInvalid("Send the state with the resolution code")
        except (repo.CaseConflict, repo.CaseInvalid) as exc:
            raise _problem(exc) from None
        if "assignee_id" in sent:
            case.assignee_id = body.assignee_id
        if "due_date" in sent:
            case.due_date = body.due_date
        await db.flush()
        await db.refresh(case)
        await audit.record(
            db,
            actor_id=user.id,
            action="case.update",
            entity="case",
            entity_id=case.id,
            before=before,
            after=audit.snapshot(case),
            origin=origin,
        )
        return await _out(db, case)


@router.post("/{case_id}/notes", status_code=status.HTTP_201_CREATED, responses={404: {}, 422: {}})
async def add_note(case_id: int, body: NoteIn, sm: Sm, user: Worker, origin: Origin) -> NoteOut:
    async with sm.begin() as db:
        if await repo.get_case(db, case_id) is None:
            raise NOT_FOUND
        note = await repo.add_note(db, case_id, body.body, user.id)
        await audit.record(
            db,
            actor_id=user.id,
            action="case.note",
            entity="case_note",
            entity_id=note.id,
            after=audit.snapshot(note),
            origin=origin,
        )
        return NoteOut(
            id=note.id,
            author_id=note.author_id,
            author_name=user.display_name,
            body=note.body,
            created_at=note.created_at,
        )


@router.post("/bulk", responses={404: {}, 409: {}, 422: {}})
async def bulk_change(body: CaseBulkIn, sm: Sm, user: Worker, origin: Origin) -> CaseBulkOut:
    ids = sorted(set(body.ids))
    async with sm.begin() as db:
        found = [c for i in ids if (c := await repo.get_case(db, i, for_update=True))]
        if len(found) != len(ids):
            raise Problem(status.HTTP_404_NOT_FOUND, "One or more cases do not exist")
        try:
            if body.assignee_id is not None:
                await repo.check_assignee(db, body.assignee_id)
            if body.state is not None:
                for case in found:  # check all first, so the batch is all or nothing
                    repo.check_state_change(case, body.state, body.resolution_code)
                for case in found:
                    await repo.change_state(db, case, body.state, body.resolution_code, user.id)
        except (repo.CaseConflict, repo.CaseInvalid) as exc:
            raise _problem(exc) from None
        if "assignee_id" in body.model_fields_set:
            for case in found:
                case.assignee_id = body.assignee_id
        await db.flush()
        change = {"ids": ids} | body.model_dump(exclude={"ids"}, exclude_unset=True)
        await audit.record(
            db, actor_id=user.id, action="case.bulk", entity="case", after=change, origin=origin
        )
    return CaseBulkOut(updated=len(ids))
