"""Reference data read from the database and turned into the engine's and parsers' types."""

from collections.abc import Sequence
from datetime import date
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportProfile, Rule, RuleCategory, RuleSet
from app.db.models.core import rule_set_category
from app.imports.profiles import Profile, Source, profile_from_json
from app.recon.period import Period
from app.recon.rules import (
    COMPANY,
    DISREGARD,
    OWN,
    AppliesTo,
    Condition,
    FieldName,
    Op,
    RuleEntry,
    build_rule_set,
)
from app.recon.rules import RuleSet as EngineRuleSet


def _period(day: date | None) -> Period | None:
    return None if day is None else Period(day.year, day.month)


# Matches nothing: what the app version before conditions reads for a rule it cannot apply.
NO_MATCH = "(?!)"


def stored(
    category: str, conditions: Sequence[Condition]
) -> tuple[str, list[dict[str, str]] | None]:
    """A rule's `pattern` and `conditions` columns. A rule that was possible before conditions is
    stored as it was then."""
    if len(conditions) == 1 and category != OWN:
        (one,) = conditions
        if one.field == COMPANY and one.op == ("is" if category == DISREGARD else "pattern"):
            return one.value, None
    return NO_MATCH, [{"field": c.field, "op": c.op, "value": c.value} for c in conditions]


def conditions_of(rule: Rule) -> tuple[Condition, ...]:
    if rule.conditions is None:
        return (
            Condition(COMPANY, "is" if rule.category == DISREGARD else "pattern", rule.pattern),
        )
    return tuple(
        Condition(cast(FieldName, c["field"]), cast(Op, c["op"]), c["value"])
        for c in rule.conditions
    )


async def categories_of(db: AsyncSession, rule_set_id: int) -> list[RuleCategory]:
    """The categories users made that this version holds, in order."""
    return list(
        await db.scalars(
            select(RuleCategory)
            .join(rule_set_category, rule_set_category.c.category_id == RuleCategory.id)
            .where(rule_set_category.c.rule_set_id == rule_set_id)
            .order_by(rule_set_category.c.position)
        )
    )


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
    own = {c.id: c.key for c in await categories_of(db, rule_set.id)}
    entries = [
        RuleEntry(
            r.category,
            r.position,
            r.pattern,
            valid_from=_period(r.valid_from),
            valid_to=_period(r.valid_to),
            source=f"rule {r.id}",
            conditions=conditions_of(r),
            own_key=own.get(r.own_category_id) if r.own_category_id is not None else None,
            applies_to=cast(AppliesTo, r.applies_to),
        )
        for r in rows
    ]
    return rule_set.id, build_rule_set(entries, list(own.values()))


async def load_profiles(db: AsyncSession) -> dict[str, Profile]:
    rows = await db.scalars(select(ImportProfile))
    return {
        r.source_type: profile_from_json(cast(Source, r.source_type), r.definition) for r in rows
    }
