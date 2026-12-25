"""Review cases (plan 4.4, phase-7 spec). A case is keyed by device or customer, not by run;
publishing a month links each unexplained device to its live case, or opens one, and closes the
case of a device that is inactive and not billed (ADR 0015)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import delete, exists, func, insert, select, tuple_, update
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AppUser, CaseEvent, CaseNote, DeviceResult, Period, ReconRun, ReviewCase
from app.db.models import ReviewCasePeriod as CasePeriod

LIVE = ("open", "investigating")


async def link_published_run(db: AsyncSession, run: ReconRun, actor_id: int) -> None:
    """In the caller's transaction: replace the month's case links with this run's."""
    links = await db.execute(
        delete(CasePeriod)
        .where(CasePeriod.period == run.period)
        .returning(CasePeriod.case_id, CasePeriod.outcome)
    )
    was = dict(links.tuples().all())
    replaced = set(was)
    unexplained = (
        select(DeviceResult.device_key, DeviceResult.outcome)
        .where(DeviceResult.run_id == run.id, DeviceResult.outcome == "unexplained")
        .subquery()
    )
    live = dict(
        (
            await db.execute(
                select(unexplained.c.device_key, ReviewCase.id).join(
                    ReviewCase,
                    (ReviewCase.subject_type == "device")
                    & (ReviewCase.subject_key == unexplained.c.device_key)
                    & ReviewCase.state.in_(LIVE),
                )
            )
        )
        .tuples()
        .all()
    )
    # Closed cases that already had the device as unexplained in this month: they keep it.
    closed = (
        await db.execute(
            select(ReviewCase.subject_key, ReviewCase.id).where(
                ReviewCase.id.in_([i for i, outcome in was.items() if outcome == "unexplained"]),
                ReviewCase.subject_type == "device",
                ReviewCase.state.in_(CLOSED),
                ReviewCase.subject_key.in_(select(unexplained.c.device_key)),
            )
        )
    ).all()
    # Inactive and not billed in a newer month: nothing to do any more (ADR 0015).
    inactive_since = await db.scalars(
        select(unexplained.c.device_key).where(
            _in_newer_month(unexplained.c.device_key, "inactive_not_billed", run)
        )
    )
    no_case = {*live, *(key for key, _ in closed), *inactive_since}
    new_keys = [k for k in await db.scalars(select(unexplained.c.device_key)) if k not in no_case]
    if new_keys:
        opened = await db.execute(
            insert(ReviewCase).returning(ReviewCase.subject_key, ReviewCase.id),
            [
                {"subject_type": "device", "subject_key": k, "opened_in_period": run.period}
                for k in new_keys
            ],
        )
        new_ids = dict(opened.tuples().all())
        await db.execute(
            insert(CaseEvent),
            [{"case_id": i, "to_state": "open", "actor_id": actor_id} for i in new_ids.values()],
        )
        live |= new_ids
    linked = [*live.values(), *(i for _, i in closed)]
    if linked:
        await db.execute(
            insert(CasePeriod),
            [
                {"case_id": i, "period": run.period, "run_id": run.id, "outcome": "unexplained"}
                for i in linked
            ],
        )
    await _drop_untouched(db, replaced - set(live.values()), run)
    await _close_inactive(db, replaced, run, actor_id)


def _in_newer_month(device_key: Any, outcome: str, run: ReconRun) -> Any:
    """Whether a published month after the run's has the device with that outcome."""
    d = DeviceResult
    return (
        exists()
        .where(d.run_id == ReconRun.id, d.device_key == device_key, d.outcome == outcome)
        .where(ReconRun.status == "published", ReconRun.period > run.period)
    )


async def _close_inactive(
    db: AsyncSession, replaced: set[int], run: ReconRun, actor_id: int
) -> None:
    """Link the month to the case of each device that is inactive and not billed, and resolve the
    case, unless a newer published month still has the device as unexplained."""
    d = DeviceResult
    newer = _in_newer_month(ReviewCase.subject_key, "unexplained", run)
    inactive = select(d.device_key).where(d.run_id == run.id, d.outcome == "inactive_not_billed")
    found = (
        await db.execute(
            select(ReviewCase.id, ReviewCase.state, newer).where(
                ReviewCase.subject_type == "device",
                ReviewCase.subject_key.in_(inactive),
                ReviewCase.state.in_(LIVE) | ReviewCase.id.in_(replaced),
            )
        )
    ).tuples()
    rows = found.all()
    if not rows:
        return
    await db.execute(
        insert(CasePeriod),
        [
            {
                "case_id": i,
                "period": run.period,
                "run_id": run.id,
                "outcome": "inactive_not_billed",
            }
            for i, _, _ in rows
        ],
    )
    closing = [(i, state) for i, state, needed in rows if state in LIVE and not needed]
    if not closing:
        return
    await db.execute(
        update(ReviewCase)
        .where(ReviewCase.id.in_([i for i, _ in closing]))
        .values(state="resolved", resolution_code="not_billable")
    )
    await db.execute(
        insert(CaseEvent),
        [
            {"case_id": i, "from_state": state, "to_state": "resolved", "actor_id": actor_id}
            for i, state in closing
        ],
    )


async def _drop_untouched(db: AsyncSession, case_ids: set[int], run: ReconRun) -> None:
    """A case the replaced run opened, with nothing done to it and no other month, goes."""
    if not case_ids:
        return
    events = select(func.count()).where(CaseEvent.case_id == ReviewCase.id).scalar_subquery()
    await db.execute(
        delete(ReviewCase).where(
            ReviewCase.id.in_(case_ids),
            ReviewCase.opened_in_period == run.period,
            ReviewCase.state == "open",
            ReviewCase.assignee_id.is_(None),
            ReviewCase.due_date.is_(None),
            ~exists().where(CaseNote.case_id == ReviewCase.id),
            ~exists().where(CasePeriod.case_id == ReviewCase.id),
            events == 1,
        )
    )


# The workflow (phase-7 spec): a closed case can only be reopened.
TRANSITIONS: dict[str, frozenset[str]] = {
    "open": frozenset({"investigating", "resolved", "approved_exception"}),
    "investigating": frozenset({"open", "resolved", "approved_exception"}),
    "resolved": frozenset({"open"}),
    "approved_exception": frozenset({"open"}),
}
CLOSED = frozenset({"resolved", "approved_exception"})
RESOLUTION_CODES = ("billed_in_ax", "not_billable", "terminated", "duplicate", "other")


class CaseConflict(Exception):
    """The change clashes with the case's state or with another live case (409)."""


class CaseInvalid(Exception):
    """The change is incomplete or names something that does not exist (422)."""


def _periods() -> Any:
    return (
        select(func.array_agg(aggregate_order_by(CasePeriod.period, CasePeriod.period)))
        .where(CasePeriod.case_id == ReviewCase.id)
        .scalar_subquery()
    )


def _waiting() -> Any:
    """The case's months whose run was removed and that have no new one yet (ADR 0009)."""
    return (
        select(func.array_agg(aggregate_order_by(CasePeriod.period, CasePeriod.period)))
        .where(CasePeriod.case_id == ReviewCase.id, CasePeriod.run_id.is_(None))
        .scalar_subquery()
    )


async def list_cases(
    db: AsyncSession,
    *,
    state: str | None,
    only: str | None = None,
    today: date | None = None,
    assignee_id: int | None,
    period: date | None,
    subject_type: str | None,
    subject_key: str | None,
    after_id: int | None,
    limit: int,
) -> list[tuple[ReviewCase, list[date], list[date]]]:
    """Each case with its months, and those of them that wait for new data."""
    query = select(ReviewCase, _periods(), _waiting()).order_by(ReviewCase.id).limit(limit)
    if state is not None:
        query = query.where(ReviewCase.state == state)
    if only is not None:
        query = query.where(ReviewCase.state.in_(LIVE))
    if only == "overdue":
        query = query.where(ReviewCase.due_date < today)
    if assignee_id is not None:
        query = query.where(ReviewCase.assignee_id == assignee_id)
    if period is not None:
        query = query.where(
            exists().where(CasePeriod.case_id == ReviewCase.id, CasePeriod.period == period)
        )
    if subject_type is not None:
        query = query.where(ReviewCase.subject_type == subject_type)
    if subject_key is not None:
        query = query.where(ReviewCase.subject_key == subject_key)
    if after_id is not None:
        query = query.where(ReviewCase.id > after_id)
    return [(c, list(p or []), list(w or [])) for c, p, w in (await db.execute(query)).tuples()]


async def live_counts(db: AsyncSession, today: date) -> tuple[int, int]:
    """Live cases (open or investigating), and how many of them are past their due date."""
    row = (
        await db.execute(
            select(func.count(), func.count().filter(ReviewCase.due_date < today)).where(
                ReviewCase.state.in_(LIVE)
            )
        )
    ).one()
    return int(row[0]), int(row[1])


async def get_case(
    db: AsyncSession, case_id: int, *, for_update: bool = False
) -> ReviewCase | None:
    query = select(ReviewCase).where(ReviewCase.id == case_id)
    return await db.scalar(query.with_for_update() if for_update else query)


async def case_periods(db: AsyncSession, case_id: int) -> list[CasePeriod]:
    query = select(CasePeriod).where(CasePeriod.case_id == case_id).order_by(CasePeriod.period)
    return list(await db.scalars(query))


async def case_notes(db: AsyncSession, case_id: int) -> list[tuple[CaseNote, str | None]]:
    query = (
        select(CaseNote, AppUser.display_name)
        .outerjoin(AppUser, AppUser.id == CaseNote.author_id)
        .where(CaseNote.case_id == case_id)
        .order_by(CaseNote.id)
    )
    return list((await db.execute(query)).tuples())


async def case_events(db: AsyncSession, case_id: int) -> list[tuple[CaseEvent, str | None]]:
    query = (
        select(CaseEvent, AppUser.display_name)
        .outerjoin(AppUser, AppUser.id == CaseEvent.actor_id)
        .where(CaseEvent.case_id == case_id)
        .order_by(CaseEvent.id)
    )
    return list((await db.execute(query)).tuples())


async def user_name(db: AsyncSession, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    return await db.scalar(select(AppUser.display_name).where(AppUser.id == user_id))


async def open_case(
    db: AsyncSession, *, subject_type: str, subject_key: str, period: date, actor_id: int
) -> ReviewCase:
    if await db.scalar(select(Period.id).where(Period.period == period)) is None:
        raise CaseInvalid("That month is not open in the portal")
    live = select(ReviewCase.id).where(
        ReviewCase.subject_type == subject_type,
        ReviewCase.subject_key == subject_key,
        ReviewCase.state.in_(LIVE),
    )
    if await db.scalar(live) is not None:
        raise CaseConflict("This subject already has an open case")
    case = ReviewCase(subject_type=subject_type, subject_key=subject_key, opened_in_period=period)
    db.add(case)
    await db.flush()
    db.add(CaseEvent(case_id=case.id, to_state="open", actor_id=actor_id))
    await db.flush()
    await db.refresh(case)
    return case


def check_state_change(case: ReviewCase, to: str, resolution_code: str | None) -> None:
    """Raises if the case may not move to state to; a no-op change is allowed."""
    if to == case.state:
        return
    if to not in TRANSITIONS[case.state]:
        raise CaseConflict(f"A case that is {case.state} cannot become {to}")
    if to in CLOSED and resolution_code is None:
        raise CaseInvalid(f"A case can only become {to} with a resolution code")


async def change_state(
    db: AsyncSession, case: ReviewCase, to: str, resolution_code: str | None, actor_id: int
) -> None:
    check_state_change(case, to, resolution_code)
    if to == case.state:
        if to in CLOSED and resolution_code is not None:
            case.resolution_code = resolution_code
        return
    db.add(CaseEvent(case_id=case.id, from_state=case.state, to_state=to, actor_id=actor_id))
    case.state = to
    case.resolution_code = resolution_code if to in CLOSED else None
    try:
        await db.flush()  # reopening clashes with the live-subject index if another case is live
    except IntegrityError:
        raise CaseConflict("This subject already has another open case") from None


async def check_assignee(db: AsyncSession, user_id: int) -> None:
    found = await db.scalar(
        select(AppUser.id).where(AppUser.id == user_id, AppUser.is_active.is_(True))
    )
    if found is None:
        raise CaseInvalid("The assignee is not an active user")


async def add_note(db: AsyncSession, case_id: int, body: str, author_id: int) -> CaseNote:
    note = CaseNote(case_id=case_id, body=body, author_id=author_id)
    db.add(note)
    await db.flush()
    await db.refresh(note)
    return note


@dataclass(frozen=True, slots=True)
class Context:
    """What the files say about a case's subject, from one month's published run."""

    period: date | None  # the month it comes from; None: no published run to read
    device: DeviceResult | None  # a device case's row in that run
    name: str | None  # 3DT company or AX customer name; a customer case's name
    unit_name: str | None  # 3DT unit name or AX vehicle


NO_CONTEXT = Context(None, None, None, None)


async def _source_runs(
    db: AsyncSession, cases: Sequence[ReviewCase]
) -> dict[int, tuple[date, int]]:
    """Each case's newest linked month and its run; a case with no month linked (opened by
    hand) reads the published run of the month it was opened in, if there is one."""
    ids = [c.id for c in cases]
    newest = select(CasePeriod.case_id, CasePeriod.period, CasePeriod.run_id).where(
        CasePeriod.case_id.in_(ids), CasePeriod.run_id.is_not(None)
    )
    newest = newest.distinct(CasePeriod.case_id).order_by(
        CasePeriod.case_id, CasePeriod.period.desc()
    )
    found = {i: (p, r) for i, p, r in (await db.execute(newest)).tuples() if r}
    months = {c.opened_in_period for c in cases if c.id not in found}
    if months:
        published = select(ReconRun.period, ReconRun.id).where(
            ReconRun.period.in_(months), ReconRun.status == "published"
        )
        runs = {p: r for p, r in (await db.execute(published)).tuples()}
        for c in cases:
            if c.id not in found and c.opened_in_period in runs:
                found[c.id] = (c.opened_in_period, runs[c.opened_in_period])
    return found


async def contexts(db: AsyncSession, cases: Sequence[ReviewCase]) -> dict[int, Context]:
    """Each case's Context, in a fixed number of queries whatever the number of cases."""
    if not cases:
        return {}
    runs = await _source_runs(db, cases)
    linked = [(c, runs[c.id][1]) for c in cases if c.id in runs]
    devices = [(r, c.subject_key) for c, r in linked if c.subject_type == "device"]
    customers = [(r, c.subject_key) for c, r in linked if c.subject_type == "customer"]
    d = DeviceResult
    rows: dict[tuple[int, str], DeviceResult] = {}
    if devices:
        query = select(d).where(tuple_(d.run_id, d.device_key).in_(devices))
        rows = {(x.run_id, x.device_key): x for x in await db.scalars(query)}
    names: dict[tuple[int, str], str] = {}
    if customers:
        query_ = (
            select(d.run_id, d.customer_key, func.max(d.ax_billing_customer_name))
            .where(tuple_(d.run_id, d.customer_key).in_(customers), d.customer_from_ax)
            .group_by(d.run_id, d.customer_key)
        )
        names = {(r, k): n for r, k, n in (await db.execute(query_)).tuples() if n}
    out: dict[int, Context] = {}
    for c in cases:
        if c.id not in runs:
            out[c.id] = NO_CONTEXT
            continue
        period, run_id = runs[c.id]
        if c.subject_type == "customer":
            name = names.get((run_id, c.subject_key), c.subject_key)
            out[c.id] = Context(period, None, name, None)
            continue
        row = rows.get((run_id, c.subject_key))
        if row is None:
            out[c.id] = Context(period, None, None, None)
            continue
        out[c.id] = Context(
            period,
            row,
            row.td_company or row.ax_billing_customer_name,
            row.td_unit_name or row.ax_vehicle,
        )
    return out
