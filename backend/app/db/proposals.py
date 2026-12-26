"""Requests to the AI for dashboard widgets (ADR 0013): the job, its limits, and looking up names.

The request is kept in its job only, because it may name a customer: it is not logged or audited,
GET /jobs/{id} does not show it, and app.db.retention deletes it after two days. What is sent to
the provider is the request, its language and the list of choices, never data of the portal.
"""

import json
from datetime import datetime, timedelta
from typing import Any, TypedDict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai_providers import Provider
from app.dashboards import proposals
from app.dashboards.measures import MEASURES
from app.db import jobs, measures
from app.db.exports import fold
from app.db.models import Job, ReconRun
from app.db.rules import all_categories
from app.ui_languages import LANGUAGES

PROPOSAL_JOB = "widget_proposal"
A_DAY = 20  # requests one person may make in 24 hours, since each costs money
OPTIONS = 20


class Waiting(Exception):  # noqa: N818 - reads as the condition
    """The person's last request is not answered yet."""


class DailyLimit(Exception):  # noqa: N818 - as Waiting
    """The person has made A_DAY requests in 24 hours."""


async def start(
    db: AsyncSession, *, run_id: int, text: str, lang: str, user_id: int, now: datetime
) -> int:
    # Two presses at once must not pay twice.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"{PROPOSAL_JOB}:{user_id}"))))
    own = select(func.count()).where(Job.kind == PROPOSAL_JOB, Job.created_by == user_id)
    if await db.scalar(own.where(Job.status.in_(("queued", "running")))):
        raise Waiting
    since = func.now() - timedelta(days=1)
    if (await db.scalar(own.where(Job.created_at > since)) or 0) >= A_DAY:
        raise DailyLimit
    payload = {"run_id": run_id, "text": text, "lang": lang}
    return await jobs.add_job(
        db, PROPOSAL_JOB, payload, now=now, max_attempts=2, created_by=user_id
    )


async def own_job(db: AsyncSession, job_id: int, user_id: int) -> Job | None:
    return await db.scalar(
        select(Job).where(Job.id == job_id, Job.kind == PROPOSAL_JOB, Job.created_by == user_id)
    )


def proposal_handler(provider: Provider) -> jobs.Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        request = {"request": payload["text"], "language": LANGUAGES[payload["lang"]]}
        answer = await provider.propose_widgets(
            json.dumps(request, ensure_ascii=False), proposals.choices(), proposals.schema()
        )
        return {**proposals.read(answer), "model": provider.model}

    return handle


class Option(TypedDict):
    key: str
    label: str
    devices: int


class Name(TypedDict):
    """A name of the request and the values of the run it can mean, most devices first."""

    dimension: str
    text: str
    key: str | None  # the only one it can mean
    options: list[Option]
    more: bool


async def look_up(
    db: AsyncSession, run: ReconRun, names: list[tuple[str | None, proposals.LookUp]]
) -> list[Name]:
    """Each name with the measure of its widget, which says where its values are. The same name can
    be in several widgets, so each dimension is read once from each place."""
    found: dict[tuple[bool, str], list[tuple[str, str, int]]] = {}
    greek: dict[str, str] = {}
    out = []
    for key, name in names:
        dimension, text = name["dimension"], name["text"]
        measure = None if key is None else MEASURES.get(key)
        at = (measure is not None and measure.family == "agreement", dimension)
        if at not in found:
            found[at], _ = await measures.choices(db, run, measure, dimension)
        want = fold(text)
        # What each value is called: a category has two names, and its key means nothing.
        if dimension == "category":
            greek = greek or {c.key: c.name_el for c in await all_categories(db)}
            called = {r[0]: (fold(r[1]), fold(greek[r[0]])) for r in found[at]}
        elif dimension == "distributor":  # its key is a number, which nobody means
            called = {r[0]: (fold(r[1]), fold(r[1])) for r in found[at]}
        else:
            called = {r[0]: (fold(r[1].strip()), fold(r[0])) for r in found[at]}
        hits = [r for r in found[at] if any(want in name for name in called[r[0]])]
        hits.sort(key=lambda r: (-r[2], r[1], r[0]))
        # "Alpha" means the customer ALPHA, although ALPHA TRANS holds the word too.
        exact = [r for r in hits if want in called[r[0]]]
        sure = exact if len(exact) == 1 else hits
        out.append(
            Name(
                dimension=dimension,
                text=text,
                key=sure[0][0] if len(sure) == 1 else None,
                options=[Option(key=k, label=label, devices=n) for k, label, n in hits[:OPTIONS]],
                more=len(hits) > OPTIONS,
            )
        )
    return out
