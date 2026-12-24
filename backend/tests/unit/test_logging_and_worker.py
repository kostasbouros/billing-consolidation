import asyncio
import json
import logging
from pathlib import Path

import pytest

from app.logging_config import JsonFormatter
from app.worker import run


def test_log_records_are_one_json_object_per_line() -> None:
    record = logging.LogRecord("app.x", logging.WARNING, __file__, 1, "db %s", ("down",), None)

    line = JsonFormatter().format(record)

    data = json.loads(line)
    assert data["level"] == "WARNING"
    assert data["logger"] == "app.x"
    assert data["message"] == "db down"
    assert "\n" not in line


def test_worker_returns_when_asked_to_stop() -> None:
    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(run(stop))
        await asyncio.sleep(0)
        assert not task.done()
        stop.set()
        await asyncio.wait_for(task, timeout=1)

    asyncio.run(main())


def test_worker_runs_jobs_until_none_is_due_then_waits() -> None:
    async def main() -> list[str]:
        stop = asyncio.Event()
        calls: list[str] = []
        queue = [True, True, False]

        async def step() -> bool:
            calls.append("step")
            if not queue:
                stop.set()
                return False
            return queue.pop(0)

        await asyncio.wait_for(run(stop, step, poll_s=0), timeout=1)
        return calls

    # Two jobs, an empty queue (wait), then the step that asks to stop.
    assert asyncio.run(main()) == ["step", "step", "step", "step"]


def test_a_job_in_progress_finishes_before_the_worker_stops() -> None:
    async def main() -> list[str]:
        stop = asyncio.Event()
        events: list[str] = []

        async def step() -> bool:
            events.append("start")
            stop.set()  # SIGTERM arrives mid-job
            await asyncio.sleep(0)
            events.append("end")
            return True

        await asyncio.wait_for(run(stop, step, poll_s=60), timeout=1)
        return events

    assert asyncio.run(main()) == ["start", "end"]


@pytest.mark.parametrize(
    ("provider", "ai"),
    [("", set()), ("anthropic", {"ai_summary", "ui_translate", "widget_proposal"})],
)
def test_the_worker_knows_the_import_run_and_export_jobs(
    monkeypatch: pytest.MonkeyPatch, provider: str, ai: set[str]
) -> None:
    from app.config import get_settings
    from app.worker import handlers

    # Set in the shell so a developer's .env cannot change the answer.
    monkeypatch.setenv("AI_SUMMARY_PROVIDER", provider)
    get_settings.cache_clear()
    try:
        assert set(handlers()) == {"import_batch", "recon_run", "export", "retention"} | ai
    finally:
        get_settings.cache_clear()


def test_the_worker_adds_the_retention_job_once_a_day() -> None:
    from datetime import timedelta

    from app.worker import periodic

    assert periodic() == [("retention", timedelta(days=1))]


def test_with_a_watch_folder_the_worker_also_imports_from_it_every_5_minutes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from datetime import timedelta

    from app.config import get_settings
    from app.worker import handlers, periodic

    monkeypatch.setenv("IMPORT_WATCH_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        assert ("folder_import", timedelta(minutes=5)) in periodic()
        assert "folder_import" in handlers()
    finally:
        monkeypatch.delenv("IMPORT_WATCH_DIR")
        get_settings.cache_clear()
