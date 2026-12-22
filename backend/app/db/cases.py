"""Review cases (plan 4.4, phase-7 spec). A case is keyed by device or customer, not by run;
publishing a month links each unexplained device to its live case, or opens one."""

from sqlalchemy import delete, exists, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CaseEvent, CaseNote, DeviceResult, ReconRun, ReviewCase
from app.db.models import ReviewCasePeriod as CasePeriod

LIVE = ("open", "investigating")


async def link_published_run(db: AsyncSession, run: ReconRun, actor_id: int) -> None:
    """In the caller's transaction: replace the month's case links with this run's."""
    replaced = set(
        await db.scalars(
            delete(CasePeriod).where(CasePeriod.period == run.period).returning(CasePeriod.case_id)
        )
    )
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
        ).tuples().all()
    )
    new_keys = [k for k in await db.scalars(select(unexplained.c.device_key)) if k not in live]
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
    if live:
        await db.execute(
            insert(CasePeriod),
            [
                {"case_id": i, "period": run.period, "run_id": run.id, "outcome": "unexplained"}
                for i in live.values()
            ],
        )
    await _drop_untouched(db, replaced - set(live.values()), run)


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
