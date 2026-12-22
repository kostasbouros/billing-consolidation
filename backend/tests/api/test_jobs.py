"""Job queue: core.job claimed with FOR UPDATE SKIP LOCKED (Phase 3 spec)."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import jobs
from app.db.models import Job
from app.imports.errors import ImportFileError

T0 = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def _run[T](url: str, work: Callable[[async_sessionmaker[AsyncSession]], Awaitable[T]]) -> T:
    async def go() -> T:
        engine = create_async_engine(url)
        try:
            return await work(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    return asyncio.run(go())


async def _job(sm: async_sessionmaker[AsyncSession], job_id: int) -> Job:
    async with sm() as db:
        job = await db.get(Job, job_id)
        assert job is not None
        return job


def _handler(raises: Exception | None = None, calls: list[int] | None = None) -> jobs.Handler:
    async def handle(
        payload: dict[str, Any], _: async_sessionmaker[AsyncSession]
    ) -> dict[str, Any]:
        if calls is not None:
            calls.append(payload["n"])
        if raises is not None:
            raise raises
        return {"done": payload["n"]}

    return handle


def test_a_queued_job_is_claimed_by_one_worker_only(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[Any, Any]:
        await jobs.enqueue(sm, "echo", {"n": 1}, now=T0)
        async with sm.begin() as a:
            first = await jobs.claim(a, "worker-a", now=T0)
            # A's transaction still holds the row lock: B skips it.
            async with sm.begin() as b:
                second = await jobs.claim(b, "worker-b", now=T0)
        return first, second

    first, second = _run(db_url, work)
    assert first is not None and first.locked_by == "worker-a"
    assert second is None


def test_a_job_runs_and_keeps_its_result(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[bool, Job, bool]:
        job_id = await jobs.enqueue(sm, "echo", {"n": 7}, now=T0)
        ran = await jobs.process_one(sm, {"echo": _handler()}, "w", now=T0, rand=lambda: 1.0)
        again = await jobs.process_one(sm, {"echo": _handler()}, "w", now=T0, rand=lambda: 1.0)
        return ran, await _job(sm, job_id), again

    ran, job, again = _run(db_url, work)
    assert ran and not again
    assert (job.status, job.result, job.attempts) == ("succeeded", {"done": 7}, 1)


def test_a_transient_error_is_retried_later_then_fails_after_max_attempts(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> list[tuple[str, datetime, int]]:
        job_id = await jobs.enqueue(sm, "echo", {"n": 1}, now=T0, max_attempts=3)
        handler = {"echo": _handler(raises=ConnectionError("db went away"))}
        seen = []
        now = T0
        for _ in range(3):
            assert await jobs.process_one(sm, handler, "w", now=now, rand=lambda: 1.0)
            job = await _job(sm, job_id)
            seen.append((job.status, job.run_after, job.attempts))
            # Not due yet: nothing to claim one second before run_after.
            if job.status == "queued":
                assert not await jobs.process_one(
                    sm, handler, "w", now=job.run_after - timedelta(seconds=1), rand=lambda: 1.0
                )
            now = job.run_after
        return seen

    seen = _run(db_url, work)
    # Backoff with rand = 1.0: 30 s after the first failure, 60 s after the second.
    assert seen[0] == ("queued", T0 + timedelta(seconds=30), 1)
    assert seen[1] == ("queued", T0 + timedelta(seconds=90), 2)
    assert seen[2][0] == "failed" and seen[2][2] == 3


def test_the_backoff_is_jittered_and_capped() -> None:
    assert jobs.backoff(1, rand=lambda: 0.0) == timedelta(seconds=15)  # half of 30 s
    assert jobs.backoff(2, rand=lambda: 1.0) == timedelta(seconds=60)
    assert jobs.backoff(20, rand=lambda: 1.0) == jobs.BACKOFF_CAP


def test_an_import_file_error_fails_at_once(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> Job:
        job_id = await jobs.enqueue(sm, "echo", {"n": 1}, now=T0, max_attempts=5)
        error = ImportFileError("f.xlsx: missing column 'IMEI'")
        await jobs.process_one(sm, {"echo": _handler(raises=error)}, "w", now=T0, rand=lambda: 1.0)
        return await _job(sm, job_id)

    job = _run(db_url, work)
    assert (job.status, job.attempts) == ("failed", 1)
    assert job.last_error == "ImportFileError: f.xlsx: missing column 'IMEI'"


def test_an_unexpected_error_keeps_only_its_type(db_url: str) -> None:
    # Messages of unexpected errors may hold a cell value (an IMEI); they are not stored.
    async def work(sm: async_sessionmaker[AsyncSession]) -> Job:
        job_id = await jobs.enqueue(sm, "echo", {"n": 1}, now=T0, max_attempts=1)
        error = ValueError("bad value 356938035643809")
        await jobs.process_one(sm, {"echo": _handler(raises=error)}, "w", now=T0, rand=lambda: 1.0)
        return await _job(sm, job_id)

    job = _run(db_url, work)
    assert (job.status, job.last_error) == ("failed", "ValueError")


def test_an_unknown_kind_fails_at_once(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> Job:
        job_id = await jobs.enqueue(sm, "nope", {}, now=T0)
        await jobs.process_one(sm, {}, "w", now=T0, rand=lambda: 1.0)
        return await _job(sm, job_id)

    job = _run(db_url, work)
    assert (job.status, job.last_error) == ("failed", "unknown job kind 'nope'")


def test_a_job_left_running_by_a_dead_worker_is_queued_again(db_url: str) -> None:
    async def work(sm: async_sessionmaker[AsyncSession]) -> tuple[int, int, Job, Job]:
        stale = await jobs.enqueue(sm, "echo", {"n": 1}, now=T0)
        fresh = await jobs.enqueue(sm, "echo", {"n": 2}, now=T0)
        async with sm.begin() as db:
            await jobs.claim(db, "dead", now=T0)
        async with sm.begin() as db:
            await jobs.claim(db, "alive", now=T0 + jobs.STALE_AFTER)
        later = T0 + jobs.STALE_AFTER + timedelta(seconds=1)
        early = await jobs.requeue_stale(sm, now=T0 + jobs.STALE_AFTER)
        count = await jobs.requeue_stale(sm, now=later)
        return early, count, await _job(sm, stale), await _job(sm, fresh)

    early, count, stale, fresh = _run(db_url, work)
    assert (early, count) == (0, 1)
    assert (stale.status, stale.locked_by, stale.locked_at) == ("queued", None, None)
    assert (fresh.status, fresh.locked_by) == ("running", "alive")


def test_a_periodic_job_is_added_once_per_interval(db_url: str) -> None:
    every = timedelta(hours=24)

    async def work(sm: async_sessionmaker[AsyncSession]) -> list[int | None]:
        return [
            await jobs.enqueue_if_due(sm, "tick", {}, every=every, now=T0),
            await jobs.enqueue_if_due(sm, "tick", {}, every=every, now=T0 + every / 2),
            await jobs.enqueue_if_due(sm, "other", {}, every=every, now=T0),
            await jobs.enqueue_if_due(sm, "tick", {}, every=every, now=T0 + every),
        ]

    first, too_soon, other_kind, next_day = _run(db_url, work)
    assert first is not None and other_kind is not None and next_day is not None
    assert too_soon is None
