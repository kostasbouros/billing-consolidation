"""Reference data read from the database and turned into the engine's and parsers' types."""

from datetime import date
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportProfile, Rule, RuleSet
from app.imports.profiles import Profile, Source, profile_from_json
from app.recon.period import Period
from app.recon.rules import RuleEntry, build_rule_set
from app.recon.rules import RuleSet as EngineRuleSet


def _period(day: date | None) -> Period | None:
    return None if day is None else Period(day.year, day.month)


async def load_rule_set(
    db: AsyncSession, version: int | None = None, *, rule_set_id: int | None = None
) -> tuple[int, EngineRuleSet]:
    """The rule set with the given id or version, or the latest. Returns its id and the
    engine RuleSet."""
    query = select(RuleSet).order_by(RuleSet.version.desc()).limit(1)
    if version is not None:
        query = select(RuleSet).where(RuleSet.version == version)
    if rule_set_id is not None:
        query = select(RuleSet).where(RuleSet.id == rule_set_id)
    rule_set = (await db.scalars(query)).one()
    rows = await db.scalars(select(Rule).where(Rule.rule_set_id == rule_set.id))
    entries = [
        RuleEntry(
            r.category,
            r.position,
            r.pattern,
            valid_from=_period(r.valid_from),
            valid_to=_period(r.valid_to),
            source=f"rule {r.id}",
        )
        for r in rows
    ]
    return rule_set.id, build_rule_set(entries)


async def load_profiles(db: AsyncSession) -> dict[str, Profile]:
    rows = await db.scalars(select(ImportProfile))
    return {
        r.source_type: profile_from_json(cast(Source, r.source_type), r.definition) for r in rows
    }
