"""Exports (plan 6.3): POST /runs/{id}/exports starts an export job; GET /exports/{id} and
/exports/{id}/download fetch it. The export id is its job's id. Starting needs exports:create;
fetching needs runs:read and a run the caller may read.

POST /runs/{id}/list-exports does the same for the list behind a team KPI. Starting and fetching
those needs lists:export, so an export id is no way around it."""

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal, get_args

from fastapi import APIRouter, Depends, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, model_validator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_now, get_origin, get_sm, get_upload_dir
from app.api.problems import Problem
from app.api.v1.runs import readable_run
from app.auth.deps import require
from app.auth.models import User
from app.dashboards.catalogue import Filters
from app.dashboards.fields import FIELDS, can_be_blank
from app.db import audit, batches, jobs, runs
from app.db.exports import (
    EXPORT_JOB,
    HAS_RESULTS,
    LIST_VIEW,
    PART,
    TYPED,
    WORKBOOK_VIEW,
    export_dir,
    list_payload,
    new_payload,
)
from app.db.models import Job
from app.db.results import DeviceFilter
from app.dimensions import DeviceListName, UnexplainedGroup

router = APIRouter(tags=["exports"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
NOT_FOUND = "Export not found"


class ExportIn(BaseModel):
    format: Literal["xlsx", "csv"]
    view: Literal["devices", "customers", "unexplained", "active-findings", "overdue"] | None = None
    region: Literal["greece", "international", "all"] = "greece"

    @model_validator(mode="after")
    def _csv_needs_its_view(self) -> "ExportIn":
        if self.format == "csv" and self.view is None:
            raise ValueError("a csv export needs a view")
        return self


class ListFilters(Filters):
    """The widgets' filters and those only the device grid has."""

    unexplained_group: UnexplainedGroup | None = None
    category: str | None = None  # a key of /rule-categories
    blank: list[str] | None = None
    fields: dict[str, str] | None = None  # columns of the files: "ax.network_provider"


class ListExportIn(BaseModel):
    """filters: as in the Devices address; a typed one starts with ~ and matches part of a name."""

    list: DeviceListName | Literal["customers_gap", "overdue_lines", "active_not_billed"]
    filters: ListFilters = ListFilters()

    @model_validator(mode="after")
    def _filters_fit(self) -> "ListExportIn":
        given = self.filters.model_dump(exclude_none=True)
        if given and self.list not in get_args(DeviceListName):
            raise ValueError("only a device list takes filters")
        columns = given.get("fields", {})
        if columns.keys() - FIELDS.keys() or not all(columns.values()):
            raise ValueError("no such column")
        if not all(can_be_blank(b) for b in given.get("blank", [])):
            raise ValueError("no such filter to be blank")
        if any(str(v).startswith(PART) and k not in TYPED for k, v in given.items()):
            raise ValueError("that filter takes a whole value")
        if DeviceFilter(**given).contradicts():
            raise ValueError("a filter can't be blank and have a value")
        return self


class ExportStarted(BaseModel):
    export_id: int


class ExportOut(BaseModel):
    id: int
    run_id: int
    format: str
    view: str
    region: str
    status: str
    file_name: str | None
    rows: int | None
    error: str | None


@router.post(
    "/runs/{run_id}/exports",
    status_code=status.HTTP_202_ACCEPTED,
    responses={404: {}, 409: {"description": "The run has no results"}},
)
async def start_export(
    run_id: int,
    body: ExportIn,
    sm: Sm,
    user: Annotated[User, Depends(require("exports:create"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> ExportStarted:
    payload = new_payload(run_id, body.format, body.view or WORKBOOK_VIEW, body.region)
    return await _start(run_id, payload, sm, user, origin, now)


@router.post(
    "/runs/{run_id}/list-exports",
    status_code=status.HTTP_202_ACCEPTED,
    responses={404: {}, 409: {"description": "The run has no results"}},
)
async def start_list_export(
    run_id: int,
    body: ListExportIn,
    sm: Sm,
    user: Annotated[User, Depends(require("lists:export"))],
    origin: Annotated[audit.Origin, Depends(get_origin)],
    now: Annotated[datetime, Depends(get_now)],
) -> ExportStarted:
    """The rows of a team KPI's list as xlsx, with the filters the screen has on."""
    payload = list_payload(run_id, body.list, body.filters.model_dump(exclude_none=True))
    return await _start(run_id, payload, sm, user, origin, now)


async def _start(
    run_id: int,
    payload: dict[str, Any],
    sm: async_sessionmaker[AsyncSession],
    user: User,
    origin: audit.Origin,
    now: datetime,
) -> ExportStarted:
    async with sm.begin() as db:
        run = await readable_run(db, run_id, user)
        if run.status not in HAS_RESULTS:
            raise Problem(status.HTTP_409_CONFLICT, f"The run has no results; it is {run.status}")
        # Held until the job is saved, so the run can't be removed in between (app.db.removal).
        if not await runs.hold(db, run_id):
            raise Problem(status.HTTP_404_NOT_FOUND, "Run not found")
        job_id = await jobs.add_job(db, EXPORT_JOB, payload, now=now, created_by=user.id)
        job = await db.get(Job, job_id)
        await audit.record(
            db,
            actor_id=user.id,
            action="export.create",
            entity="job",
            entity_id=job_id,
            after=None if job is None else audit.snapshot(job),
            origin=origin,
        )
    return ExportStarted(export_id=job_id)


async def _export(db: AsyncSession, export_id: int, user: User) -> Job:
    job = await batches.get_job(db, export_id)
    if job is None or job.kind != EXPORT_JOB:
        raise Problem(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    if job.payload["view"] == LIST_VIEW and "lists:export" not in user.permissions:
        raise Problem(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    await readable_run(db, int(job.payload["run_id"]), user)
    return job


@router.get("/exports/{export_id}", responses={404: {}})
async def get_export(
    export_id: int, sm: Sm, user: Annotated[User, Depends(require("runs:read"))]
) -> ExportOut:
    async with sm() as db:
        job = await _export(db, export_id, user)
    p, result = job.payload, job.result or {}
    return ExportOut(
        id=job.id,
        run_id=p["run_id"],
        format=p["format"],
        view=p["view"],
        region=p["region"],
        status=job.status,
        file_name=result.get("name"),
        rows=result.get("rows"),
        error=job.last_error,
    )


@router.get(
    "/exports/{export_id}/download",
    response_class=FileResponse,
    responses={404: {}, 409: {"description": "Not built yet"}},
)
async def download_export(
    export_id: int,
    sm: Sm,
    user: Annotated[User, Depends(require("runs:read"))],
    upload_dir: Annotated[Path, Depends(get_upload_dir)],
) -> FileResponse:
    async with sm() as db:
        job = await _export(db, export_id, user)
    if job.status != "succeeded" or not job.result:
        raise Problem(status.HTTP_409_CONFLICT, f"The export is not ready; it is {job.status}")
    path = export_dir(upload_dir) / job.result["file"]
    if not await asyncio.to_thread(path.exists):
        raise Problem(status.HTTP_404_NOT_FOUND, "The export file is no longer kept")
    return FileResponse(path, filename=job.result["name"])
