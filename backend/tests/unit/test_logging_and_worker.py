import asyncio
import json
import logging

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
