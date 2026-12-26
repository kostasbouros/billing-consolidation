"""The export job (Phase 4 spec): one view of a run written as a file under
UPLOAD_DIR/exports, never a public path. The job row is the export's record: its payload says
what to build, its result where the file is and what to call it.

The file is written to a temporary name and renamed, so a job that runs twice leaves one
whole file. No euro fields (ADR 0001).
"""

import asyncio
import csv
import os
import unicodedata
import uuid
from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import kpi_lists, marks, results
from app.db.batches import setting
from app.db.distributors import file_names
from app.db.jobs import Handler, PermanentJobError
from app.db.models import (
    ActiveUnitFinding,
    BillingOverdueLine,
    CustomerResult,
    DeviceResult,
    ReconRun,
)
from app.db.results import DeviceFilter
from app.db.rules import category_names
from app.exports.workbook import build_list, build_workbook
from app.recon.engine import DeviceResult as EngineDevice
from app.recon.engine import Outcome
from app.recon.period import Period

EXPORT_JOB = "export"
WORKBOOK_VIEW = "workbook"  # the xlsx export holds every view
LIST_VIEW = "list"  # the xlsx of one team KPI's list; the payload names it
VIEWS = ("devices", "customers", "unexplained", "active-findings", "overdue")
REGIONS = ("greece", "international", "all")
HAS_RESULTS = ("succeeded", "published")

DEVICE_COLUMNS = (
    "device_key",
    "outcome",
    "on_invoice",
    "on_ax",
    "customer_key",
    "customer_from_ax",
    "td_region",
    "td_company",
    "td_unit_name",
    "td_services",
    "td_invoice_no",
    "ax_billing_customer_code",
    "ax_billing_customer_name",
    "ax_vehicle",
    "ax_entities",
    "ax_products",
    "review_reason",
    "probable_swap",
    "unexplained_group",
    "unit_status",
    "last_data_days",
    "product_info",
    "unit_model",
    "sim",
    "created_date",
)
# Set by hand (app.db.marks), after the run's own columns. The monthly workbook has none of them.
MARK_COLUMNS = ("marked_product", "marked_status")
# The category users made (ADR 0016), by its English name as the headers are English. It comes after
# the earlier columns, and the distributor (ADR 0017) after it, so they keep their place.
CATEGORY_COLUMN = "category_name"
DISTRIBUTOR_COLUMN = "distributor_name"
ADDED_COLUMNS = (*MARK_COLUMNS, CATEGORY_COLUMN, DISTRIBUTOR_COLUMN)
CUSTOMER_COLUMNS = (
    "customer_key",
    "customer_from_ax",
    "customer_name",
    "td_devices",
    "ax_devices",
    "matched_id",
    "matched_vehicle",
    "routes",
    "template",
    "standby",
    "once",
    "ended_line_still_invoiced",
    "unexplained",
    "ax_only",
    "gap",
    "flag",
    "own_category",
    "distributor_names",
)
FINDING_COLUMNS = (
    "device_key",
    "finding",
    "company",
    "unit_name",
    "product_type",
    CATEGORY_COLUMN,
    DISTRIBUTOR_COLUMN,
)
OVERDUE_COLUMNS = ("ax_line_id", "ax_entity", "agreement", "line_no", "kind", "due")


def export_dir(upload_dir: Path) -> Path:
    return upload_dir / "exports"


def new_payload(run_id: int, fmt: str, view: str, region: str) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "format": fmt,
        "view": view,
        "region": region,
        "file": uuid.uuid4().hex,
    }


def list_payload(run_id: int, name: str, filters: dict[str, Any]) -> dict[str, Any]:
    return {**new_payload(run_id, "xlsx", LIST_VIEW, "all"), "list": name, "filters": filters}


def download_name(period: date, payload: dict[str, Any]) -> str:
    if payload["view"] == LIST_VIEW:
        return f"{payload['list']}_{period:%Y-%m}.xlsx"
    if payload["format"] == "xlsx":  # today's name: Reconciliation_2026-11_Greece.xlsx
        return f"Reconciliation_{period:%Y-%m}_{payload['region'].title()}.xlsx"
    return f"{payload['view']}_{period:%Y-%m}_{payload['region']}.{payload['format']}"


def _region(region: str) -> list[ColumnElement[bool]]:
    """Keep the region's 3DT devices; devices that are on no invoice have no region and stay."""
    if region == "all":
        return []
    return [or_(DeviceResult.td_region == region, DeviceResult.td_region.is_(None))]


async def _rows(
    db: AsyncSession, run_id: int, view: str, region: str
) -> tuple[Sequence[str], list[Any]]:
    model: Any
    columns: Sequence[str]
    where: list[ColumnElement[bool]] = []
    if view in ("devices", "unexplained"):
        model, columns = DeviceResult, DEVICE_COLUMNS
        where = _region(region)
        if view == "unexplained":
            where.append(DeviceResult.outcome == "unexplained")
    elif view == "customers":
        model, columns = CustomerResult, CUSTOMER_COLUMNS
    elif view == "active-findings":
        model, columns = ActiveUnitFinding, FINDING_COLUMNS
    else:
        model, columns = BillingOverdueLine, OVERDUE_COLUMNS
    rows = await db.scalars(select(model).where(model.run_id == run_id, *where).order_by(model.id))
    if model is DeviceResult:
        return (*columns, *ADDED_COLUMNS), await _with_marks(db, list(rows))
    if model is CustomerResult:
        return columns, await _with_names(db, run_id, list(rows))
    if model is ActiveUnitFinding:
        return columns, await _with_labels(db, list(rows))
    return columns, list(rows)


async def _with_names(db: AsyncSession, run_id: int, rows: list[Any]) -> list[Any]:
    """The customer rows, each with its customer_name and distributor_names as plain attributes for
    the writers."""
    known = await file_names(db)
    names = await results.customer_names(db, rows)
    of = await results.customer_distributors(db, run_id, rows)
    for r, name, ids in zip(rows, names, of, strict=True):
        r.customer_name = name
        r.distributor_names = sorted(known[i] for i in ids)
    return rows


async def _with_marks(db: AsyncSession, rows: list[Any]) -> list[Any]:
    """The device rows, each with its MARK_COLUMNS as plain attributes for the writers."""
    marked = await marks.current(db, [r.device_key for r in rows])
    for r in rows:
        mark = marked.get(r.device_key)
        r.marked_product = mark.product if mark else None
        r.marked_status = mark.status if mark else None
    return await _with_labels(db, rows)


async def _with_labels(db: AsyncSession, rows: list[Any]) -> list[Any]:
    """The rows, each with the names of its category and distributor, for the writers."""
    names, known = await category_names(db), await file_names(db)
    for r in rows:
        r.distributor_name = known.get(r.distributor_id)
        r.category_name = None if r.category is None else names[r.category]
    return rows


FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def cell(value: Any) -> str:
    """A cell as text. Text that starts like a formula gets a leading apostrophe, so a company
    name such as '=1+1' cannot run when the file is opened in a spreadsheet."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return str(value)


def write_csv(path: Path, columns: Sequence[str], rows: Iterable[Any]) -> None:
    """UTF-8 with BOM, so Excel opens the Greek text correctly."""
    temp = path.with_suffix(".part")
    with temp.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([cell(getattr(row, c)) for c in columns])
    os.replace(temp, path)


def _engine_device(row: DeviceResult) -> EngineDevice:
    """A stored device row as the engine's type, for the workbook builder."""
    return EngineDevice(
        device_key=row.device_key,
        outcome=Outcome(row.outcome),
        on_invoice=row.on_invoice,
        on_ax=row.on_ax,
        customer_id=row.customer_key,
        customer_from_ax=row.customer_from_ax,
        td_region=row.td_region,
        td_company=row.td_company,
        td_unit_name=row.td_unit_name,
        td_services=tuple(row.td_services),
        td_invoice_no=row.td_invoice_no,
        ax_billing_customer_code=row.ax_billing_customer_code,
        ax_billing_customer_name=row.ax_billing_customer_name,
        ax_vehicle=row.ax_vehicle,
        ax_entities=tuple(row.ax_entities),
        ax_products=tuple(row.ax_products),
        review_reason=row.review_reason,
        probable_swap=row.probable_swap,
        unexplained_group=row.unexplained_group,
        unit_status=row.unit_status,
        last_data_days=row.last_data_days,
        product_info=row.product_info,
        unit_model=row.unit_model,
        sim=row.sim,
        created_date=row.created_date,
        category=row.category,
    )


def write_workbook(path: Path, book: Workbook) -> None:
    temp = path.with_suffix(".part")
    book.save(temp)
    os.replace(temp, path)


async def _workbook(db: AsyncSession, run: ReconRun, region: str) -> Workbook:
    rows = list(
        await db.scalars(
            select(DeviceResult).where(DeviceResult.run_id == run.id).order_by(DeviceResult.id)
        )
    )
    known = await file_names(db)
    silent = int(await setting(db, "silent_unit_days") or 90)
    return build_workbook(
        [_engine_device(r) for r in rows],
        period=Period(run.period.year, run.period.month),
        region=region,
        silent_unit_days=silent,
        category_names=await category_names(db),
        distributors={
            r.device_key: known[r.distributor_id] for r in rows if r.distributor_id is not None
        },
    )


# A filter typed on the Devices screen: part of the value, ignoring case and accents
# (frontend/src/devices/typed.ts). Without the mark the value is matched whole.
PART = "~"
TYPED: dict[str, Callable[[DeviceResult], str]] = {
    "customer": lambda d: d.customer_key,
    "company": lambda d: d.td_company or "",
    "product": lambda d: d.product_info or "",
    "service": lambda d: "\n".join(d.td_services),
}


def fold(text: str) -> str:
    """As fold() in frontend/src/analysis/table.ts, so the file holds the rows on screen."""
    apart = unicodedata.normalize("NFD", text)
    return "".join(c for c in apart if not unicodedata.category(c).startswith("M")).lower()


def _header(column: str) -> str:
    names = {"td": "3DT", "ax": "AX", "sim": "SIM", "no": "no."}
    words = [names.get(w, w) for w in column.split("_")]
    return " ".join([words[0][0].upper() + words[0][1:], *words[1:]])


def _list_cell(value: Any) -> Any:
    """As cell(), but numbers and dates stay what they are. Excel has no time zones."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    return value


async def _list_book(db: AsyncSession, run: ReconRun, payload: dict[str, Any]) -> Workbook:
    name, filters = payload["list"], payload["filters"]
    columns: Sequence[str]
    if name == "customers_gap":
        rows = await _with_names(db, run.id, list(await kpi_lists.other_rows(db, run, name)))
        columns = CUSTOMER_COLUMNS
    elif name == "overdue_lines":
        columns, rows = OVERDUE_COLUMNS, list(await kpi_lists.other_rows(db, run, name))
    elif name == "active_not_billed":
        columns = FINDING_COLUMNS
        rows = await _with_labels(db, list(await kpi_lists.other_rows(db, run, name)))
    else:
        typed = {k: fold(v[len(PART) :]) for k, v in filters.items() if str(v).startswith(PART)}
        exact = DeviceFilter(**{k: v for k, v in filters.items() if k not in typed})
        columns = DEVICE_COLUMNS
        rows = [
            d
            for d in await kpi_lists.list_devices(db, run, name, exact, after_id=None, limit=None)
            if all(want in fold(TYPED[k](d)) for k, want in typed.items())
        ]
        columns, rows = (*columns, *ADDED_COLUMNS), await _with_marks(db, rows)
    cells = [[_list_cell(getattr(r, c)) for c in columns] for r in rows]
    return build_list(name, [_header(c) for c in columns], cells)


def export_handler(upload_dir: Path) -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        async with sm() as db:
            run = await db.get(ReconRun, int(payload["run_id"]))
            if run is None or run.status not in HAS_RESULTS:
                raise PermanentJobError("the run has no results to export")
            if payload["view"] == LIST_VIEW:
                book = await _list_book(db, run, payload)
            elif payload["format"] == "xlsx":
                book = await _workbook(db, run, payload["region"])
            else:
                columns, rows = await _rows(db, run.id, payload["view"], payload["region"])
        folder = export_dir(upload_dir)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{payload['file']}.{payload['format']}"
        if payload["format"] == "xlsx":
            await asyncio.to_thread(write_workbook, path, book)
            sheet = book.worksheets[0] if payload["view"] == LIST_VIEW else book["Device detail"]
            count = sheet.max_row - 1
        else:
            await asyncio.to_thread(write_csv, path, columns, rows)
            count = len(rows)
        return {"file": path.name, "name": download_name(run.period, payload), "rows": count}

    return handle
