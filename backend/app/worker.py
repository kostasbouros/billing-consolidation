"""Background worker: runs jobs from core.job (app.db.jobs).

On SIGTERM or Ctrl+C it finishes the job in progress, then exits; Docker Compose gives it
stop_grace_period to do so. A job left running by a worker that died is queued again after
app.db.jobs.STALE_AFTER.
"""

import asyncio
import logging
import os
import random
import signal
import socket
from collections.abc import Awaitable, Callable, Mapping
from datetime import UTC, datetime, timedelta

from app.config import get_settings
from app.db import jobs
from app.logging_config import configure_logging

log = logging.getLogger("app.worker")

Step = Callable[[], Awaitable[bool]]
POLL_S = 2.0


def handlers() -> Mapping[str, jobs.Handler]:
    """Job kind -> handler."""
    from app.db.exports import EXPORT_JOB, export_handler
    from app.db.imports import IMPORT_JOB, import_handler
    from app.db.retention import RETENTION_JOB, retention_handler
    from app.db.run_job import run_handler
    from app.db.runs import RUN_JOB

    settings = get_settings()
    upload_dir = settings.upload_dir
    kinds = {
        IMPORT_JOB: import_handler(upload_dir),
        RUN_JOB: run_handler(),
        EXPORT_JOB: export_handler(upload_dir),
        RETENTION_JOB: retention_handler(upload_dir),
    }
    from app.ai_providers import get_provider

    provider = get_provider(settings)
    if provider is not None:
        from app.db.summary import SUMMARY_JOB, summary_handler

        kinds[SUMMARY_JOB] = summary_handler(provider)
        from app.db.ui_texts import TRANSLATE_JOB, translate_handler

        kinds[TRANSLATE_JOB] = translate_handler(provider)
        from app.db.proposals import PROPOSAL_JOB, proposal_handler

        kinds[PROPOSAL_JOB] = proposal_handler(provider)
    if settings.import_watch_dir is not None:
        from app.folder_import import FOLDER_IMPORT_JOB, folder_import_handler

        kinds[FOLDER_IMPORT_JOB] = folder_import_handler(settings.import_watch_dir, upload_dir)
    return kinds


def periodic() -> list[tuple[str, timedelta]]:
    """Jobs the worker adds on a timer: (kind, how often). Each gets {"now": ...} as payload."""
    from app.db.retention import RETENTION_JOB
    from app.folder_import import FOLDER_IMPORT_JOB

    timers = [(RETENTION_JOB, timedelta(days=1))]
    if get_settings().import_watch_dir is not None:
        timers.append((FOLDER_IMPORT_JOB, timedelta(minutes=5)))
    return timers


SCHEDULE_EVERY = timedelta(minutes=1)


async def run(stop: asyncio.Event, step: Step | None = None, *, poll_s: float = POLL_S) -> None:
    """Call step (run one job) until stop is set; wait poll_s when no job was due."""
    log.info("worker: started")
    while not stop.is_set():
        if step is not None and await step():
            continue
        try:
            await asyncio.wait_for(stop.wait(), timeout=poll_s)
        except TimeoutError:
            pass
    log.info("worker: stopped")


def _job_step() -> Step:
    from app.db.engine import get_sessionmaker  # DB only when run for real

    sm = get_sessionmaker()
    kinds = handlers()
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    timers = periodic()
    checked: datetime | None = None

    async def step() -> bool:
        nonlocal checked
        now = datetime.now(UTC)
        if checked is None or now - checked >= SCHEDULE_EVERY:
            checked = now
            for kind, every in timers:
                await jobs.enqueue_if_due(sm, kind, {"now": now.isoformat()}, every=every, now=now)
        await jobs.requeue_stale(sm, now=now)
        return await jobs.process_one(sm, kinds, worker_id, now=now, rand=random.random)

    return step


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows event loop; Ctrl+C still raises KeyboardInterrupt
            pass
    await run(stop, _job_step())


if __name__ == "__main__":
    configure_logging(get_settings().log_level)
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass
