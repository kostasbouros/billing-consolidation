from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_sm
from app.api.problems import Problem
from app.auth.deps import require
from app.db import batches
from app.db.proposals import PROPOSAL_JOB

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobOut(BaseModel):
    id: int
    kind: str
    status: str
    attempts: int
    max_attempts: int
    run_after: datetime
    last_error: str | None
    result: dict[str, Any] | None


@router.get("/{job_id}", dependencies=[Depends(require("jobs:read"))], responses={404: {}})
async def get_job(
    job_id: int, sm: Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
) -> JobOut:
    async with sm() as db:
        job = await batches.get_job(db, job_id)
    # A request for widgets is its author's own (GET /dashboard-proposals/{id}).
    if job is None or job.kind == PROPOSAL_JOB:
        raise Problem(status.HTTP_404_NOT_FOUND, "Job not found")
    return JobOut(
        id=job.id,
        kind=job.kind,
        status=job.status,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        run_after=job.run_after,
        last_error=job.last_error,
        result=job.result,
    )
