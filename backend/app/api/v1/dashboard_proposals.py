"""Dashboard widgets proposed by the AI (ADR 0013). A request is answered by the worker; its author
reads the answer, picks from it and saves the dashboard as usual. Nothing is stored in a dashboard
here."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.api.deps import get_builder_enabled, get_now, get_origin, get_summary_enabled
from app.api.problems import Problem
from app.api.v1.periods import Sm
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.proposals import NotPossible, Refused
from app.db import audit, proposals
from app.ui_languages import LANGUAGES

router = APIRouter(prefix="/dashboard-proposals", tags=["dashboards"])
Builder = Annotated[User, Depends(require("dashboards:create"))]
Request = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


class ProposalIn(BaseModel):
    run_id: int  # names in the request are looked up in this run
    text: Request
    lang: str = Field("el", description="The language of the reasons it gives")

    @field_validator("lang")
    @classmethod
    def _known(cls, value: str) -> str:
        if value not in LANGUAGES:
            raise ValueError("not a language of the portal")
        return value


class ProposalStarted(BaseModel):
    id: int


class ProposedWidget(BaseModel):
    type: str
    version: int
    config: dict[str, Any]  # without the filters whose name is not settled: see names
    names: list[proposals.Name]
    why: str


class ProposalOut(BaseModel):
    status: Literal["waiting", "ready", "failed"]
    error: str | None = None
    widgets: list[ProposedWidget] = []
    refused: list[Refused] = []
    not_possible: list[NotPossible] = []
    left_out: int = 0


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        404: {},
        409: {"description": "Off, or the last request is not answered yet"},
        429: {"description": "The day's requests are used up"},
    },
)
async def ask(
    body: ProposalIn,
    sm: Sm,
    user: Builder,
    builder: Annotated[bool, Depends(get_builder_enabled)],
    ai: Annotated[bool, Depends(get_summary_enabled)],
    now: Annotated[datetime, Depends(get_now)],
    origin: Annotated[audit.Origin, Depends(get_origin)],
) -> ProposalStarted:
    if not (builder and ai):
        raise Problem(status.HTTP_409_CONFLICT, "Asking the AI for widgets is off on this server")
    async with sm.begin() as db:
        await readable_run(db, body.run_id, user)
        try:
            job_id = await proposals.start(
                db, run_id=body.run_id, text=body.text, lang=body.lang, user_id=user.id, now=now
            )
        except proposals.Waiting:
            raise Problem(
                status.HTTP_409_CONFLICT, "Your last request is not answered yet"
            ) from None
        except proposals.DailyLimit:
            raise Problem(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"You can ask {proposals.A_DAY} times in 24 hours",
            ) from None
        # The request may name a customer, so only its length is recorded.
        await audit.record(
            db,
            actor_id=user.id,
            action="widget_proposal.create",
            entity="job",
            entity_id=job_id,
            after={"kind": proposals.PROPOSAL_JOB, "payload": {"characters": len(body.text)}},
            origin=origin,
        )
    return ProposalStarted(id=job_id)


@router.get("/{proposal_id}", responses={404: {}})
async def read(proposal_id: int, sm: Sm, user: Builder) -> ProposalOut:
    async with sm() as db:
        job = await proposals.own_job(db, proposal_id, user.id)
        if job is None:
            raise Problem(status.HTTP_404_NOT_FOUND, "No such request")
        # Its names are matched with this run's, so the reader must still be allowed to see it.
        run = await readable_run(db, job.payload["run_id"], user)
        if job.status == "failed":
            error = (job.last_error or "").removeprefix("PermanentJobError: ")
            return ProposalOut(status="failed", error=error)
        if job.result is None:
            return ProposalOut(status="waiting")
        got = job.result
        names = await proposals.look_up(
            db, run, [(w["config"].get("measure"), n) for w in got["widgets"] for n in w["look_up"]]
        )
    widgets = []
    for w in got["widgets"]:
        own, names = names[: len(w["look_up"])], names[len(w["look_up"]) :]
        config = dict(w["config"])
        settled = {n["dimension"]: n["key"] for n in own if n["key"] is not None}
        if settled:
            config["filters"] = {**config.get("filters", {}), **settled}
        widgets.append(
            ProposedWidget(type=w["type"], version=1, config=config, names=own, why=w["why"])
        )
    return ProposalOut(
        status="ready",
        widgets=widgets,
        refused=got["refused"],
        not_possible=got["not_possible"],
        left_out=got["left_out"],
    )
