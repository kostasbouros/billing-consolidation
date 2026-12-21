"""Cursor pagination (plan 6): ?cursor=&limit=. The cursor is opaque to clients."""

from typing import Annotated

from fastapi import Query, status
from pydantic import BaseModel

from app.api.problems import Problem

MAX_LIMIT = 200

Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Cursor = Annotated[str | None, Query(description="next_cursor of the previous page")]


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


def decode(cursor: str | None) -> int | None:
    if cursor is None:
        return None
    if not cursor.isdigit():
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown cursor")
    return int(cursor)


def page[T](items: list[T], last_id: int | None, limit: int) -> Page[T]:
    """A full page may have a next one; a short page is the last."""
    return Page(items=items, next_cursor=str(last_id) if len(items) == limit else None)
