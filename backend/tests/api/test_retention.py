"""Retention job (Phase 8 spec): files and rows that name people go after retention_months.

The fixture month is 2026-11. With the default 24 months, the cut-off is the first day of the
month 24 months before 'now': on 2028-11-15 it is 2026-11-01 (November kept), on 2028-12-01 it
is 2026-12-01 (November purged).
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.db import jobs, retention
from tests.api.portal import Portal
from tests.api.test_publish_lock_api import _publish, _ran

KEPT_ON = datetime(2028, 11, 15, 3, 0, tzinfo=UTC)
PURGED_ON = datetime(2028, 12, 1, 3, 0, tzinfo=UTC)


def _published_month(portal: Portal) -> int:
    run_id = _ran(portal)
    with portal.client("billing_manager") as c:
        assert _publish(c, run_id).status_code == 200
    return run_id


def _purge(portal: Portal, now: datetime) -> dict[str, int]:
    return asyncio.run(retention.purge(portal.sm, portal.upload_dir, now=now))


def _count(portal: Portal, table: str) -> int:
    return int(portal.query(f"SELECT count(*) FROM {table}")[0][0])  # noqa: S608 - fixed names


def test_cutoff_is_the_first_of_the_month_retention_months_back() -> None:
    assert retention.cutoff(KEPT_ON, months=24).isoformat() == "2026-11-01"
    assert retention.cutoff(PURGED_ON, months=24).isoformat() == "2026-12-01"
    assert retention.cutoff(datetime(2027, 1, 31, tzinfo=UTC), months=1).isoformat() == "2026-12-01"


def test_a_month_inside_the_window_is_kept(portal: Portal) -> None:
    _published_month(portal)
    files = sorted(p.name for p in portal.upload_dir.iterdir() if p.is_file())

    assert _purge(portal, KEPT_ON)["batches"] == 0
    assert _count(portal, "staging.import_batch") == 3
    assert _count(portal, "recon.recon_run") == 1
    assert sorted(p.name for p in portal.upload_dir.iterdir() if p.is_file()) == files


def test_a_month_past_the_window_loses_its_files_lines_and_runs_but_keeps_its_kpis(
    portal: Portal,
) -> None:
    _published_month(portal)
    kpis_before = portal.query("SELECT td_units, matched, match_pct FROM recon.period_kpi")
    # One case resolved long ago, one still open: only the closed one goes.
    case_ids = [r[0] for r in portal.query("SELECT id FROM core.review_case ORDER BY id")]
    assert len(case_ids) >= 2
    portal.query(
        "UPDATE core.review_case SET state = 'resolved', resolution_code = 'other', "
        "updated_at = '2026-01-01' WHERE id = :i RETURNING id",
        i=case_ids[0],
    )

    counts = _purge(portal, PURGED_ON)

    assert counts["batches"] == 3
    assert counts["runs"] == 1
    assert counts["cases"] == 1
    for table in (
        "staging.import_batch",
        "staging.td_invoice_line",
        "staging.ax_agreement_line",
        "staging.unit_snapshot_row",
        "recon.recon_run",
        "recon.device_result",
        "core.review_case_period",
    ):
        assert _count(portal, table) == 0, table
    assert [p for p in portal.upload_dir.iterdir() if p.is_file()] == []
    assert portal.query("SELECT td_units, matched, match_pct FROM recon.period_kpi") == kpis_before
    assert portal.query("SELECT run_id FROM recon.period_kpi") == [(None,)]
    assert _count(portal, "core.review_case") == len(case_ids) - 1
    assert portal.audit()[-1]["action"] == "retention.purge"
    assert portal.audit()[-1]["after"]["batches"] == 3


def test_a_unit_listing_a_newer_run_still_uses_is_kept(portal: Portal) -> None:
    _published_month(portal)
    unit_batch = portal.query(
        "SELECT id FROM staging.import_batch WHERE source_type = 'unit_listing'"
    )[0][0]
    portal.query("INSERT INTO core.period (period) VALUES ('2027-01-01') RETURNING id")
    portal.query(
        "INSERT INTO recon.recon_run (period, unit_batch_id, engine_version, status) "
        "VALUES ('2027-01-01', :b, 'test', 'succeeded') RETURNING id",
        b=unit_batch,
    )

    counts = _purge(portal, PURGED_ON)

    assert counts["batches"] == 2
    assert portal.query("SELECT id FROM staging.import_batch") == [(unit_batch,)]


def test_every_unit_listing_a_newer_run_still_uses_is_kept(portal: Portal) -> None:
    _published_month(portal)
    ((unit_batch,),) = portal.query(
        "SELECT id FROM staging.import_batch WHERE source_type = 'unit_listing'"
    )
    portal.query("INSERT INTO core.period (period) VALUES ('2027-01-01') RETURNING id")
    portal.query(
        "INSERT INTO recon.recon_run (period, unit_batch_ids, engine_version, status) "
        "VALUES ('2027-01-01', ARRAY[:b]::bigint[], 'test', 'succeeded') RETURNING id",
        b=unit_batch,
    )
    assert _purge(portal, PURGED_ON)["batches"] == 2
    assert portal.query("SELECT id FROM staging.import_batch") == [(unit_batch,)]


def test_purging_twice_does_nothing_the_second_time(portal: Portal) -> None:
    _published_month(portal)
    _purge(portal, PURGED_ON)
    assert _purge(portal, PURGED_ON) == {
        "batches": 0,
        "runs": 0,
        "cases": 0,
        "marks": 0,
        "files": 0,
    }


def test_finished_periodic_jobs_older_than_30_days_are_deleted(portal: Portal) -> None:
    # The folder import adds a job every 5 minutes (about 105,000 a year); only they and the
    # retention job's own go. A summary keeps its text in its job, so it stays.
    def job(kind: str, days_ago: int, status: str) -> int:
        async def add() -> int:
            async with portal.sm.begin() as db:
                return await jobs.add_job(db, kind, {}, now=KEPT_ON - timedelta(days=days_ago))

        job_id = asyncio.run(add())
        portal.query(
            "UPDATE core.job SET status = :s WHERE id = :i RETURNING id", s=status, i=job_id
        )
        return job_id

    gone = [job("folder_import", 31, "succeeded"), job("retention", 31, "failed")]
    kept = [
        job("folder_import", 29, "succeeded"),
        job("folder_import", 31, "queued"),
        job("ai_summary", 31, "succeeded"),
        job("export", 31, "succeeded"),
    ]

    _purge(portal, KEPT_ON)

    left = {row[0] for row in portal.query("SELECT id FROM core.job")}
    assert left.isdisjoint(gone)
    assert set(kept) <= left
