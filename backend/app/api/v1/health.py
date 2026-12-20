import logging
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.db.engine import ping_database

router = APIRouter(prefix="/health", tags=["health"])
log = logging.getLogger(__name__)

DbCheck = Callable[[], Awaitable[None]]


def get_db_check() -> DbCheck:
    return ping_database


@router.get("")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"description": "Database unavailable"}})
async def readiness(check: Annotated[DbCheck, Depends(get_db_check)]) -> JSONResponse:
    try:
        await check()
    except Exception as exc:  # any failure means not ready; the cause goes to the log only
        log.warning("readiness: database check failed: %s", type(exc).__name__)
        return JSONResponse({"status": "not_ready", "database": "unavailable"}, status_code=503)
    return JSONResponse({"status": "ready", "database": "ok"})
