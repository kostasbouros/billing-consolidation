"""Versioned classification rules (phase-7 spec). A save writes version N+1; no version is
ever changed, so a past run can still be explained and re-run with the rules it used."""

from collections import Counter
from dataclasses import dataclass
from datetime import date

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DeviceResult, ReconRun, Rule, RuleCategory, RuleSet
from app.db.models.core import rule_set_category
from app.db.reference import categories_of, stored
from app.db.run_job import reconcile_run
from app.recon.rules import OWN, AppliesTo, Condition
from app.recon.rules import RuleSet as EngineRuleSet

# Shown in this order: the disregard list first, then the engine's category order.
CATEGORY_ORDER = ("disregard", "routes", "template", "standby", "once", OWN)
ABSENT = "absent"  # a device on one side of the comparison only (a disregard rule moves it)


class StaleVersion(Exception):
    """Someone saved a newer version since the editor loaded the rules (409)."""


@dataclass(frozen=True)
class Move:
    device_key: str
    from_outcome: str
    to_outcome: str


@dataclass(frozen=True)
class Preview:
    run_id: int
    devices: list[Move]
    kpis_before: dict[str, object]
    kpis_after: dict[str, object]
    categories: list[tuple[str, int, int]]  # own category key, devices before, devices after

    def moves(self) -> list[tuple[str, str, int]]:
        counts = Counter((m.from_outcome, m.to_outcome) for m in self.devices)
        return sorted((a, b, n) for (a, b), n in counts.items())


async def get_version(db: AsyncSession, version: int | None) -> RuleSet | None:
    query = select(RuleSet).order_by(RuleSet.version.desc()).limit(1)
    if version is not None:
        query = select(RuleSet).where(RuleSet.version == version)
    return await db.scalar(query)


async def versions(db: AsyncSession) -> list[RuleSet]:
    return list(await db.scalars(select(RuleSet).order_by(RuleSet.version.desc())))


async def rules_of(db: AsyncSession, rule_set_id: int) -> list[Rule]:
    rows = await db.scalars(select(Rule).where(Rule.rule_set_id == rule_set_id))
    return sorted(rows, key=lambda r: (CATEGORY_ORDER.index(r.category), r.position))


async def all_categories(db: AsyncSession) -> list[RuleCategory]:
    """Every category users ever saved, the oldest first."""
    return list(await db.scalars(select(RuleCategory).order_by(RuleCategory.id)))


async def category_names(db: AsyncSession) -> dict[str, str]:
    """The English name of every category by its key, for files. One the latest version of the rules
    no longer lists is marked, as on screen: a newer category may have its name."""
    latest = await get_version(db, None)
    listed = set() if latest is None else {c.key for c in await categories_of(db, latest.id)}
    return {
        c.key: c.name_en if c.key in listed else f"{c.name_en} (deleted)"
        for c in await all_categories(db)
    }


@dataclass(frozen=True)
class NewCategory:
    key: str
    name_el: str
    name_en: str


@dataclass(frozen=True)
class NewRule:
    category: str
    conditions: tuple[Condition, ...]
    valid_from: date | None
    valid_to: date | None
    note: str | None
    own_key: str | None = None
    applies_to: AppliesTo = "all"


async def _save_categories(
    db: AsyncSession, rule_set_id: int, categories: list[NewCategory]
) -> dict[str, int]:
    """Names them, adds the new ones and lists them in the version; returns key -> id."""
    known = {c.key: c for c in await all_categories(db)}
    ids: dict[str, int] = {}
    for position, new in enumerate(categories, start=1):
        row = known.get(new.key)
        if row is None:
            row = RuleCategory(key=new.key, name_el=new.name_el, name_en=new.name_en)
            db.add(row)
            await db.flush()
        else:
            row.name_el, row.name_en = new.name_el, new.name_en
        ids[new.key] = row.id
        await db.execute(
            insert(rule_set_category).values(
                rule_set_id=rule_set_id, category_id=row.id, position=position
            )
        )
    return ids


async def save_version(
    db: AsyncSession,
    base_version: int,
    note: str,
    categories: list[NewCategory],
    rules: list[NewRule],
    user_id: int,
) -> RuleSet:
    """Writes the categories and rules as the next version; positions follow the list order."""
    latest = await db.scalar(
        select(RuleSet).order_by(RuleSet.version.desc()).limit(1).with_for_update()
    )
    current = latest.version if latest is not None else 0
    if current != base_version:
        raise StaleVersion(f"The rules were changed since version {base_version}; reload them")
    rule_set = RuleSet(version=current + 1, note=note, created_by=user_id)
    db.add(rule_set)
    try:
        await db.flush()
    except IntegrityError:
        raise StaleVersion("Another version was saved at the same time; reload the rules") from None
    category_id = await _save_categories(db, rule_set.id, categories)
    position: Counter[str] = Counter()
    for r in rules:
        position[r.category] += 1
        pattern, conditions = stored(r.category, r.conditions)
        db.add(
            Rule(
                rule_set_id=rule_set.id,
                category=r.category,
                position=position[r.category],
                pattern=pattern,
                conditions=conditions,
                own_category_id=None if r.own_key is None else category_id[r.own_key],
                applies_to=r.applies_to,
                valid_from=r.valid_from,
                valid_to=r.valid_to,
                note=r.note,
            )
        )
    await db.flush()
    await db.refresh(rule_set)
    return rule_set


async def published_run(db: AsyncSession, period: date) -> ReconRun | None:
    return await db.scalar(
        select(ReconRun).where(ReconRun.period == period, ReconRun.status == "published")
    )


async def preview(db: AsyncSession, run: ReconRun, rules: EngineRuleSet) -> Preview:
    """The run's month re-reconciled in memory with the given rules; writes nothing."""
    result, _, _, kpi_after = await reconcile_run(db, run, rules)
    stored_rows = (
        await db.execute(
            select(DeviceResult.device_key, DeviceResult.outcome, RuleCategory.key)
            .outerjoin(RuleCategory, RuleCategory.id == DeviceResult.category_id)
            .where(DeviceResult.run_id == run.id)
        )
    ).all()
    before = {key: outcome for key, outcome, _ in stored_rows}
    own_before = Counter(own for _, _, own in stored_rows if own is not None)
    own_after = Counter(d.category for d in result.devices if d.category is not None)
    after = {d.device_key: d.outcome.value for d in result.devices}
    moved = [
        Move(key, before.get(key, ABSENT), after.get(key, ABSENT))
        for key in sorted(before.keys() | after.keys())
        if before.get(key, ABSENT) != after.get(key, ABSENT)
    ]
    kpi_before = dict((run.totals or {}).get("kpi", {}))
    # The draft's categories in order, then those it no longer has.
    keys = dict.fromkeys([*(c.key for c in rules.own), *sorted(own_before)])
    categories = [(key, own_before[key], own_after[key]) for key in keys]
    return Preview(run.id, moved, kpi_before, dict(kpi_after), categories)
