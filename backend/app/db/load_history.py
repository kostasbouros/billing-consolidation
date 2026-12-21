"""One-off load of dash_history.csv (monthly_recon.py's trend file) into recon.period_kpi.

Run with:  uv run python -m app.db.load_history <dash_history.csv>

One row per month, run_id empty, so the trend chart starts before the first portal run. The file
must have exactly the columns monthly_recon.py writes (any order); anything else is refused and
nothing is loaded. Loading again changes nothing, and a month that has a published run is left
alone and reported. Output names months and counts only.
"""

import asyncio
import csv
import io
import logging
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import PeriodKpi, ReconRun

log = logging.getLogger("app.history")

MONTH = "month"
COUNTS = (
    "td_units",
    "ax_units",
    "matched",
    "td_only",
    "ax_only",
    "routes",
    "templates",
    "standby",
    "once",
    "name_matched",
    "probable_swaps",
    "td_only_name_match",
    "ax_only_name_match",
    "td_only_silent_90d",
    "ax_vehicles_without_serial",
    "customers_ok",
    "customers_gap",
    "customers_routes",
)


class HistoryFileError(Exception):
    """The file cannot be loaded. The message names a line or column, never a cell value."""


@dataclass(frozen=True)
class HistoryRow:
    period: date
    values: dict[str, int | None]


@dataclass(frozen=True)
class LoadReport:
    loaded: list[str]  # months written, in order
    skipped: list[str]  # months with a published run


def _month(text: str, line: int) -> date:
    parts = text.strip().split("-")
    if len(parts) != 2 or not all(p.isdigit() for p in parts) or len(parts[0]) != 4:
        raise HistoryFileError(f"line {line}: the month is not YYYY-MM")
    year, month = int(parts[0]), int(parts[1])
    if not 1 <= month <= 12:
        raise HistoryFileError(f"line {line}: the month is not YYYY-MM")
    return date(year, month, 1)


def _count(text: str, line: int, column: str) -> int | None:
    text = text.strip()
    if text == "":
        return None
    if not text.isdigit():
        raise HistoryFileError(f"line {line}: {column} is not a whole number of 0 or more")
    return int(text)


def parse_history(text: str) -> list[HistoryRow]:
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    header = next(reader, None)
    if header is None:
        raise HistoryFileError("the file is empty")
    header = [h.strip() for h in header]
    wanted = {MONTH, *COUNTS}
    missing = sorted(wanted - set(header))
    unknown = sorted(set(header) - wanted)
    if missing or unknown or len(set(header)) != len(header):
        raise HistoryFileError(
            "the header is not the one monthly_recon.py writes"
            + (f"; missing: {', '.join(missing)}" if missing else "")
            + (f"; unknown: {', '.join(unknown)}" if unknown else "")
            + ("; a column is repeated" if len(set(header)) != len(header) else "")
        )
    rows: list[HistoryRow] = []
    seen: set[date] = set()
    for line, cells in enumerate(reader, start=2):
        if not any(c.strip() for c in cells):
            continue
        if len(cells) != len(header):
            raise HistoryFileError(f"line {line}: {len(cells)} cells, the header has {len(header)}")
        by_name = dict(zip(header, cells, strict=True))
        period = _month(by_name[MONTH], line)
        if period in seen:
            raise HistoryFileError(f"{period:%Y-%m} twice (line {line})")
        seen.add(period)
        rows.append(HistoryRow(period, {c: _count(by_name[c], line, c) for c in COUNTS}))
    return rows


async def load_history(sm: async_sessionmaker[AsyncSession], path: Path) -> LoadReport:
    """All or nothing: a bad file loads no month."""
    rows = parse_history(await asyncio.to_thread(path.read_text, encoding="utf-8"))
    loaded: list[str] = []
    skipped: list[str] = []
    async with sm.begin() as db:
        published = set(
            await db.scalars(select(ReconRun.period).where(ReconRun.status == "published"))
        )
        for row in sorted(rows, key=lambda r: r.period):
            label = f"{row.period:%Y-%m}"
            if row.period in published:
                skipped.append(label)
                continue
            values = {"period": row.period, "run_id": None, **row.values}
            await db.execute(
                insert(PeriodKpi)
                .values(**values)
                .on_conflict_do_update(
                    index_elements=["period"],
                    set_=row.values,
                    where=PeriodKpi.run_id.is_(None),  # a row written by a run is not history
                )
            )
            loaded.append(label)
    return LoadReport(loaded, skipped)


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    if len(argv) != 2:
        print("usage: python -m app.db.load_history <dash_history.csv>", file=sys.stderr)
        return 2
    from app.db.engine import get_sessionmaker

    try:
        report = asyncio.run(load_history(get_sessionmaker(), Path(argv[1])))
    except (HistoryFileError, OSError) as exc:
        print(f"not loaded: {exc}", file=sys.stderr)
        return 2
    print(f"loaded {len(report.loaded)} months: {', '.join(report.loaded) or '-'}")
    if report.skipped:
        print(f"left alone, they have a published run: {', '.join(report.skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
