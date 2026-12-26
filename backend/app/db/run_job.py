"""The run job (Phase 4 spec): rebuild the engine's inputs from staging, reconcile, store.

The run moves queued -> running -> succeeded (integrity_ok true or false) or failed. Every
result row and the run's totals commit in one transaction, after the run's old rows (if a
worker died after an earlier write) are deleted, so a job run twice leaves one set of rows.

Any error fails the run at once: the engine is deterministic, so a retry would fail the same
way. Only the error type is kept (on the job); its message may hold a cell value. Logs name
the run and counts, never device keys, names or SIMs.
"""

import logging
from collections import Counter
from datetime import UTC, datetime
from functools import partial
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import distributors
from app.db.batches import setting
from app.db.engine_inputs import ax_from_batches, invoices_from_batches, units_from_batches
from app.db.imports import copy_rows
from app.db.jobs import Handler, PermanentJobError
from app.db.mappings import customer_map
from app.db.models import (
    ActiveUnitFinding,
    AxAgreementLine,
    BillingOverdueLine,
    CustomerResult,
    DeviceResult,
    ReconRun,
    RuleCategory,
)
from app.db.reference import load_rule_set
from app.imports.keys import device_key
from app.imports.units import UnitListing
from app.recon.engine import IntegrityReport, Outcome, Reconciliation, check_integrity, reconcile
from app.recon.kpis import kpis
from app.recon.period import Period
from app.recon.rules import RuleSet as EngineRuleSet

log = logging.getLogger("app.runs")

RESULT_TABLES = (DeviceResult, CustomerResult, ActiveUnitFinding, BillingOverdueLine)
FINISHED = ("succeeded", "failed", "published")


async def _locked_run(db: AsyncSession, run_id: int) -> ReconRun:
    run = await db.scalar(select(ReconRun).where(ReconRun.id == run_id).with_for_update())
    if run is None:
        raise PermanentJobError(f"run {run_id} does not exist")
    return run


async def reconcile_run(
    db: AsyncSession, run: ReconRun, rules: EngineRuleSet | None = None
) -> tuple[Reconciliation, UnitListing, dict[str, int], dict[str, Any]]:
    """The engine's result, the unit listing it used, each device's distributor, and the run's
    period_kpi values. Given rules replace the run's rule set (the rules preview); nothing is
    written."""
    if not run.unit_batch_ids:
        raise PermanentJobError(f"run {run.id} has no unit listing")
    invoices = await invoices_from_batches(db, list(run.td_batch_ids))
    ax = await ax_from_batches(db, list(run.ax_batch_ids))
    units = await units_from_batches(db, list(run.unit_batch_ids))
    if rules is None:
        _, rules = await load_rule_set(db, rule_set_id=run.rule_set_id)
    once = partial(
        reconcile,
        invoices=invoices,
        ax=ax,
        units=units,
        rules=rules,
        period=Period(run.period.year, run.period.month),
        customer_map=await customer_map(db),
    )
    result = once()
    of_device = await distributors.of_run(db, run, result, invoices, units)
    # A device's distributor depends on no outcome, so it is known from a first result; rules on
    # its region need a second one (ADR 0018).
    if of_device and rules.uses("distributor_region"):
        region = await distributors.regions(db)
        of_region = {key: region[d] for key, d in of_device.items() if d in region}
        if of_region:
            result = once(regions=of_region)
    silent_days = int(await setting(db, "silent_unit_days") or 90)
    return result, units, of_device, kpis(result, ax.lines, silent_days)


def _counts(outcomes: list[Outcome]) -> dict[str, int]:
    return {o.value: n for o, n in sorted(Counter(outcomes).items())}


def totals(result: Reconciliation) -> dict[str, Any]:
    """td_devices and td_outcomes leave out inactive_not_billed (ADR 0015); outcomes counts it."""
    devices = result.devices
    return {
        "devices": len(devices),
        "td_devices": sum(d.counted for d in devices),
        "ax_devices": sum(d.on_ax for d in devices),
        "outcomes": _counts([d.outcome for d in devices]),
        "td_outcomes": _counts([d.outcome for d in devices if d.counted]),
        "ax_outcomes": _counts([d.outcome for d in devices if d.on_ax]),
        "probable_swaps": sum(d.probable_swap for d in devices),
        "blank_imei_lines": result.blank_imei_lines,
        "disregarded_devices": result.disregarded_devices,
        "customers": len(result.customers),
        "active_unit_findings": len(result.active_units),
        "billing_flags": len(result.billing_flags),
    }


def _device_rows(
    run_id: int,
    result: Reconciliation,
    category_id: dict[str, int],
    distributor_id: dict[str, int],
) -> list[dict[str, Any]]:
    return [
        {
            "run_id": run_id,
            "device_key": d.device_key,
            "outcome": d.outcome.value,
            "on_invoice": d.on_invoice,
            "on_ax": d.on_ax,
            "customer_key": d.customer_id,
            "customer_from_ax": d.customer_from_ax,
            "td_region": d.td_region,
            "td_company": d.td_company,
            "td_unit_name": d.td_unit_name,
            "td_services": list(d.td_services),
            "td_invoice_no": d.td_invoice_no,
            "ax_billing_customer_code": d.ax_billing_customer_code,
            "ax_billing_customer_name": d.ax_billing_customer_name,
            "ax_vehicle": d.ax_vehicle,
            "ax_entities": list(d.ax_entities),
            "ax_products": list(d.ax_products),
            "review_reason": d.review_reason,
            "probable_swap": d.probable_swap,
            "unexplained_group": d.unexplained_group,
            "unit_status": d.unit_status,
            "last_data_days": d.last_data_days,
            "product_info": d.product_info,
            "unit_model": d.unit_model,
            "sim": d.sim,
            "created_date": d.created_date,
            "category_id": None if d.category is None else category_id[d.category],
            "distributor_id": distributor_id.get(d.device_key),
        }
        for d in result.devices
    ]


def _customer_rows(run_id: int, result: Reconciliation) -> list[dict[str, Any]]:
    return [
        {
            "run_id": run_id,
            "customer_key": c.customer_id,
            "customer_from_ax": c.from_ax,
            "td_devices": c.td_devices,
            "ax_devices": c.ax_devices,
            **{
                o.value: c.outcomes.get(o, 0)
                for o in Outcome
                if o is not Outcome.INACTIVE_NOT_BILLED
            },
            "gap": c.gap,
            "flag": c.flag,
        }
        for c in result.customers
    ]


def _active_rows(
    run_id: int,
    result: Reconciliation,
    units: UnitListing,
    category_id: dict[str, int],
    distributor_id: dict[str, int],
) -> list[dict[str, Any]]:
    product_type: dict[str, str | None] = {}
    for unit in units.units:
        if unit.identifier and (key := device_key(unit.identifier)):
            product_type.setdefault(key, unit.product_type)  # first row wins, as the engine
    return [
        {
            "run_id": run_id,
            "device_key": a.device_key,
            "finding": a.finding.value,
            "company": a.company,
            "unit_name": a.unit_name,
            "product_type": product_type.get(a.device_key),
            "category_id": None if a.category is None else category_id[a.category],
            "distributor_id": distributor_id.get(a.device_key),
        }
        for a in result.active_units
    ]


async def _overdue_rows(
    db: AsyncSession, run: ReconRun, result: Reconciliation
) -> list[dict[str, Any]]:
    if not result.billing_flags:
        return []
    # The staged line each flag came from; the newest file's copy, as engine_inputs keeps. Two
    # files may have different lines on the same row, so the agreement is part of the key.
    a = AxAgreementLine
    rows = await db.execute(
        select(a.id, a.ax_entity, a.source_row, a.agreement, a.line_no)
        .where(a.batch_id.in_(run.ax_batch_ids))
        .order_by(a.batch_id, a.id)
    )
    line_id = {tuple(key): line for line, *key in rows}
    return [
        {
            "run_id": run.id,
            "ax_line_id": line_id.get((f.ax_entity, f.source_row, f.agreement, f.line_no)),
            "ax_entity": f.ax_entity,
            "agreement": f.agreement,
            "line_no": f.line_no,
            "kind": f.kind,
            "due": f.due,
        }
        for f in result.billing_flags
    ]


async def _store(
    db: AsyncSession,
    run: ReconRun,
    result: Reconciliation,
    units: UnitListing,
    distributor_id: dict[str, int],
    kpi: dict[str, Any],
    report: IntegrityReport,
) -> None:
    for model in RESULT_TABLES:
        await db.execute(delete(model).where(model.run_id == run.id))
    category_id = dict((await db.execute(select(RuleCategory.key, RuleCategory.id))).tuples().all())
    await copy_rows(db, DeviceResult, _device_rows(run.id, result, category_id, distributor_id))
    await copy_rows(db, CustomerResult, _customer_rows(run.id, result))
    await copy_rows(
        db, ActiveUnitFinding, _active_rows(run.id, result, units, category_id, distributor_id)
    )
    await copy_rows(db, BillingOverdueLine, await _overdue_rows(db, run, result))
    run.totals = totals(result) | {"kpi": kpi}
    run.integrity_ok = report.passed
    run.integrity_failures = report.failures or None
    run.status = "succeeded"
    run.finished_at = datetime.now(UTC)


async def _fail(sm: async_sessionmaker[AsyncSession], run_id: int) -> None:
    async with sm.begin() as db:
        run = await _locked_run(db, run_id)
        run.status, run.finished_at = "failed", datetime.now(UTC)


def run_handler() -> Handler:
    async def handle(
        payload: dict[str, Any], sm: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        run_id = int(payload["run_id"])
        async with sm.begin() as db:
            run = await _locked_run(db, run_id)
            if run.status in FINISHED:
                return {"run_id": run_id, "status": run.status}
            run.status, run.started_at = "running", datetime.now(UTC)
        log.info("run %s: started", run_id)
        try:
            async with sm.begin() as db:
                run = await _locked_run(db, run_id)
                if run.status != "running":  # another worker finished it
                    return {"run_id": run_id, "status": run.status}
                result, units, of_device, kpi = await reconcile_run(db, run)
                report = check_integrity(result)
                await _store(db, run, result, units, of_device, kpi, report)
        except Exception as exc:
            await _fail(sm, run_id)
            log.warning("run %s: failed: %s", run_id, type(exc).__name__)
            raise PermanentJobError(f"run {run_id} failed: {type(exc).__name__}") from None
        log.info(
            "run %s: succeeded, %s devices, integrity %s",
            run_id,
            len(result.devices),
            "ok" if report.passed else f"failed ({len(report.failures)} checks)",
        )
        return {"run_id": run_id, "status": "succeeded", "integrity_ok": report.passed}

    return handle
