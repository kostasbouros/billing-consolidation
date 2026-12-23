"""Prints the published runs' totals as JSON, for the restore drill (deploy/restore_drill.sh).

Besides the totals stored on each run, it counts the run's device and customer rows by outcome,
and adds the month's period_kpi row, so a restore that lost rows shows up as a difference.
Counts only: no keys, names or other personal data. Usage: `python -m app.run_totals`.
"""

import asyncio
import json
import sys
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import CustomerResult, DeviceResult, PeriodKpi, ReconRun

KPI_SKIP = {"id", "created_at", "updated_at", "run_id", "period"}


async def published_totals(sm: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    async with sm() as db:
        runs = await db.scalars(
            select(ReconRun).where(ReconRun.status == "published").order_by(ReconRun.period)
        )
        for run in runs:
            outcomes = await db.execute(
                select(DeviceResult.outcome, func.count())
                .where(DeviceResult.run_id == run.id)
                .group_by(DeviceResult.outcome)
            )
            customers = await db.scalar(select(func.count()).where(CustomerResult.run_id == run.id))
            kpi = await db.scalar(select(PeriodKpi).where(PeriodKpi.period == run.period))
            out[run.period.isoformat()[:7]] = {
                "totals": run.totals,
                "device_rows": dict(sorted((o, n) for o, n in outcomes)),
                "customer_rows": customers,
                "kpi": None
                if kpi is None
                else {
                    c.key: str(getattr(kpi, c.key))
                    for c in kpi.__mapper__.column_attrs
                    if c.key not in KPI_SKIP
                },
            }
    return out


async def _main() -> None:
    from app.db.engine import get_sessionmaker

    json.dump(await published_totals(get_sessionmaker()), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    asyncio.run(_main())
