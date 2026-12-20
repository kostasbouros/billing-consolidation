"""Background worker. A stub until Phase 3 approves the job queue.

It starts, logs, and exits cleanly on SIGTERM or Ctrl+C, so Docker Compose can manage it.
"""

import asyncio
import logging
import signal

from app.config import get_settings
from app.logging_config import configure_logging

log = logging.getLogger("app.worker")


async def run(stop: asyncio.Event) -> None:
    log.info("worker: started (no job queue until Phase 3)")
    await stop.wait()
    log.info("worker: stopped")


async def _main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows event loop; Ctrl+C still raises KeyboardInterrupt
            pass
    await run(stop)


if __name__ == "__main__":
    configure_logging(get_settings().log_level)
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass
