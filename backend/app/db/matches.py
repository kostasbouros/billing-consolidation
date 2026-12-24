"""Column matches (ADR 0010): the one a file was read with, and those saved for later files.

import_batch.column_match holds how ("similar", "saved" or "person"), and for the last two the
source, heading row and columns (field -> heading), who chose them and when, the saved match's id
and any report date the person gave. NULL: every column had its exact name. Headings only: no
cell value is stored."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportBatch, ImportMatch
from app.imports.match import Match, headings_key
from app.imports.parse import Reading

PERSON = "person"


def to_match(stored: dict[str, Any] | None) -> Match | None:
    """The columns a person chose, for this file or an earlier one; None if nobody did."""
    if stored is None or "columns" not in stored:
        return None
    return Match(
        stored["source_type"], stored["header_row"], stored["columns"], stored.get("match_id")
    )


def report_date(stored: dict[str, Any] | None) -> datetime | None:
    given = (stored or {}).get("report_date")
    return None if given is None else datetime.fromisoformat(given)


def chosen(
    match: Match, *, given: datetime | None, user_id: int, now: datetime, before: Match | None
) -> dict[str, Any]:
    """What a person chose, to store on the batch. before: the match the file had until now,
    whose saved copy this one takes the place of."""
    return {
        "how": PERSON,
        "source_type": match.source,
        "header_row": match.header_row,
        "columns": dict(match.columns),
        "report_date": None if given is None else given.isoformat(),
        "by": user_id,
        "at": now.isoformat(),
        "match_id": None if before is None else before.id,
    }


async def saved_matches(db: AsyncSession) -> list[ImportMatch]:
    """Newest first."""
    query = select(ImportMatch).order_by(ImportMatch.updated_at.desc(), ImportMatch.id.desc())
    return list(await db.scalars(query))


def as_match(row: ImportMatch) -> Match:
    source: Any = row.source_type  # checked by the table
    return Match(source, row.header_row, row.columns, row.id)


async def after_reading(
    db: AsyncSession, batch: ImportBatch, reading: Reading
) -> dict[str, Any] | None:
    """The batch's column_match once its file has loaded. A person's match is saved now, not
    when it was sent: one the file did not bear out is not worth remembering."""
    stored = batch.column_match
    if reading.how == "person" and stored is not None:
        return {**stored, "match_id": await _save(db, stored, headings_key(reading.names))}
    if reading.how == "saved":
        row = await db.get(ImportMatch, reading.match_id)
        if row is not None:
            return {
                "how": "saved",
                "source_type": row.source_type,
                "header_row": reading.profile.header_row,
                "columns": row.columns,
                "by": row.created_by,
                "at": row.updated_at.astimezone(UTC).isoformat(),
                "match_id": row.id,
            }
    return None if reading.how == "exact" else {"how": reading.how}


async def _save(db: AsyncSession, stored: dict[str, Any], key: str) -> int:
    values = {
        "source_type": stored["source_type"],
        "header_row": stored["header_row"],
        "columns": stored["columns"],
        "created_by": stored["by"],
    }
    if stored["match_id"] is not None:
        # The match this one corrects, if it was saved for other headings.
        await db.execute(
            delete(ImportMatch).where(
                ImportMatch.id == stored["match_id"], ImportMatch.headings_key != key
            )
        )
    match_id: int | None = await db.scalar(
        insert(ImportMatch)
        .values(headings_key=key, **values)
        .on_conflict_do_update(
            index_elements=["headings_key"], set_={**values, "updated_at": func.now()}
        )
        .returning(ImportMatch.id)
    )
    assert match_id is not None
    return match_id
