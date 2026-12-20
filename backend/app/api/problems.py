"""Errors as RFC 9457 problem+json (plan section 6), with optional extension members."""

from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


class Problem(Exception):
    """An error with extension members, e.g. the id of the batch a duplicate file matches.
    title and extensions must hold no cell values (IMEIs, SIMs, plates, names)."""

    def __init__(self, status: int, title: str, **extensions: Any) -> None:
        super().__init__(title)
        self.status = status
        self.title = title
        self.extensions = extensions


def _body(status: int, title: str, **extensions: Any) -> dict[str, Any]:
    return {"type": "about:blank", "title": title, "status": status, **extensions}


async def http_problem(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    return JSONResponse(
        _body(exc.status_code, str(exc.detail)),
        status_code=exc.status_code,
        media_type="application/problem+json",
        headers=exc.headers,
    )


async def problem(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, Problem)
    return JSONResponse(
        _body(exc.status, exc.title, **exc.extensions),
        status_code=exc.status,
        media_type="application/problem+json",
    )
