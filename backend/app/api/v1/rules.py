"""Classification rules (plan 6.4, phase-7 spec): read with rules:read; preview and save with
rules:edit.

Preview re-reconciles the month's published run in memory with the edited rules and returns
the devices whose outcome would change and the new headline numbers; it writes nothing. A save
writes the list as the next version (409 if base_version is not the latest); the next run uses
it, and no published run changes.
"""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_origin, get_sm
from app.api.problems import Problem
from app.api.v1.periods import PERIOD_PATTERN, first_day
from app.auth.deps import require
from app.auth.models import User
from app.db import audit
from app.db import rules as repo
from app.db.models import Rule
from app.db.reference import categories_of, conditions_of
from app.recon.period import Period
from app.recon.rules import (
    OWN,
    AppliesTo,
    Condition,
    FieldName,
    Op,
    RuleEntry,
    build_rule_set,
    fold,
)
from app.recon.rules import RuleSet as EngineRuleSet

router = APIRouter(prefix="/rules", tags=["rules"])

Sm = Annotated[async_sessionmaker[AsyncSession], Depends(get_sm)]
Reader = Annotated[User, Depends(require("rules:read"))]
Editor = Annotated[User, Depends(require("rules:edit"))]
Origin = Annotated[audit.Origin, Depends(get_origin)]
Category = Literal["disregard", "routes", "template", "standby", "once", "own"]
MAX_RULES = 2000
MAX_CATEGORIES = 50
MAX_NAME = 80
MAX_VALUE = 500
MAX_LIST = 20_000  # characters of a pasted list, which holds at most MAX_SERIALS
PREVIEW_DEVICES_MAX = 2000


class ConditionIo(BaseModel):
    """'pattern' is a regular expression, for the 3DT company only; the others ignore case,
    accents and extra spaces. A disregarded company ignores only case.

    'one_of' is a list of serial numbers, for the serial fields only: 1000 at most, separated by
    new lines, commas, semicolons or tabs. Any other value has 500 characters at most."""

    field: FieldName
    op: Op
    value: str = Field(max_length=MAX_LIST)


class CategoryIo(BaseModel):
    """A category users made. The key is chosen once, by whoever adds it, and never changes."""

    key: str = Field(pattern=r"^[0-9a-z-]{1,64}$")
    name_el: str
    name_en: str


class RuleIo(BaseModel):
    category: Category
    own_category: str | None = Field(
        default=None, description="With category 'own': the key of one of `categories`"
    )
    applies_to: AppliesTo = Field(
        default="all",
        description="With category 'own': all devices, those without a match, or only those of"
        " them on the 3DT invoice (td_only)",
    )
    conditions: list[ConditionIo] = Field(max_length=10, description="All must match")
    valid_from: str | None = Field(default=None, pattern=PERIOD_PATTERN)
    valid_to: str | None = Field(default=None, pattern=PERIOD_PATTERN)
    note: str | None = Field(default=None, max_length=1000)

    @classmethod
    def of(cls, r: Rule, own_key: dict[int, str]) -> "RuleIo":
        return cls(
            category=r.category,  # type: ignore[arg-type]
            own_category=None if r.own_category_id is None else own_key[r.own_category_id],
            applies_to=r.applies_to,  # type: ignore[arg-type]
            conditions=[
                ConditionIo(field=c.field, op=c.op, value=c.value) for c in conditions_of(r)
            ],
            valid_from=None if r.valid_from is None else f"{r.valid_from:%Y-%m}",
            valid_to=None if r.valid_to is None else f"{r.valid_to:%Y-%m}",
            note=r.note,
        )

    def tested(self) -> tuple[Condition, ...]:
        # A disregarded name is compared exactly, so spaces around it would make it match nothing.
        trim = self.category == "disregard"
        return tuple(
            Condition(c.field, c.op, c.value.strip() if trim else c.value) for c in self.conditions
        )


class RuleSetOut(BaseModel):
    version: int
    note: str | None
    created_by: int | None
    created_at: datetime
    categories: list[CategoryIo] = Field(description="In the order they are tried")
    rules: list[RuleIo]


class VersionOut(BaseModel):
    version: int
    note: str | None
    created_by: int | None
    created_at: datetime


class RulesIn(BaseModel):
    categories: list[CategoryIo] = Field(default=[], max_length=MAX_CATEGORIES)
    rules: list[RuleIo] = Field(max_length=MAX_RULES)


class SaveIn(RulesIn):
    base_version: int
    note: str = Field(min_length=1, max_length=1000)


class RulesPreviewIn(RulesIn):
    period: str = Field(pattern=PERIOD_PATTERN, examples=["2026-11"])


class RuleMoveOut(BaseModel):
    from_outcome: str
    to_outcome: str
    devices: int


class MovedDeviceOut(BaseModel):
    device_key: str
    from_outcome: str
    to_outcome: str


class CategoryDevicesOut(BaseModel):
    key: str
    before: int
    after: int


class RulesPreviewOut(BaseModel):
    run_id: int
    moves: list[RuleMoveOut]
    devices: list[MovedDeviceOut] = Field(description=f"At most {PREVIEW_DEVICES_MAX}")
    kpis_before: dict[str, float | int | None]
    kpis_after: dict[str, float | int | None]
    categories: list[CategoryDevicesOut] = Field(description="Devices, whatever their outcome")


class RulesSavedOut(BaseModel):
    version: int


def _month(text: str | None) -> Period | None:
    return None if text is None else Period(int(text[:4]), int(text[5:7]))


def _categories(body: RulesIn) -> list[repo.NewCategory]:
    """422 naming the category (1-based, in list order) for a name that cannot be used."""
    found: list[repo.NewCategory] = []
    keys: set[str] = set()
    names: set[tuple[str, str]] = set()
    for number, c in enumerate(body.categories, start=1):
        if c.key in keys:
            raise Problem(422, f"category {number}: the same category twice")
        keys.add(c.key)
        new = repo.NewCategory(c.key, c.name_el.strip(), c.name_en.strip())
        for language, name in (("Greek", new.name_el), ("English", new.name_en)):
            if not 1 <= len(name) <= MAX_NAME:
                raise Problem(
                    422, f"category {number}: its {language} name needs 1 to {MAX_NAME} characters"
                )
            if (language, fold(name)) in names:
                raise Problem(
                    422, f"category {number}: another category has the same {language} name"
                )
            names.add((language, fold(name)))
        found.append(new)
    return found


def _engine_rules(body: RulesIn) -> EngineRuleSet:
    """422 naming the rule (1-based, in list order) for a condition or period range that cannot
    work."""
    entries = []
    for number, r in enumerate(body.rules, start=1):
        start, end = _month(r.valid_from), _month(r.valid_to)
        if start is not None and end is not None and start > end:
            raise Problem(422, f"rule {number}: valid_from is after valid_to")
        if not r.conditions:
            raise Problem(422, f"rule {number}: a rule has no condition")
        if not all(c.value for c in r.tested()):
            raise Problem(422, f"rule {number}: a condition has an empty value")
        if any(len(c.value) > MAX_VALUE and c.op != "one_of" for c in r.conditions):
            raise Problem(422, f"rule {number}: a value has more than {MAX_VALUE} characters")
        if r.category != OWN and r.own_category is not None:
            raise Problem(422, f"rule {number}: a built-in category takes no own category")
        if r.category != OWN and r.applies_to != "all":
            raise Problem(422, f"rule {number}: what it applies to is for own categories only")
        entries.append(
            RuleEntry(
                r.category,
                number,
                "",
                start,
                end,
                f"rule {number}",
                r.tested(),
                own_key=r.own_category,
                applies_to=r.applies_to,
            )
        )
    try:
        return build_rule_set(entries, [c.key for c in body.categories])
    except ValueError as exc:
        raise Problem(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


def _day(text: str | None) -> date | None:
    return None if text is None else first_day(text)


@router.get("", responses={404: {}})
async def get_rules(
    sm: Sm, _: Reader, version: Annotated[int | None, Query(ge=1)] = None
) -> RuleSetOut:
    async with sm() as db:
        rule_set = await repo.get_version(db, version)
        if rule_set is None:
            raise Problem(status.HTTP_404_NOT_FOUND, "No such rules version")
        rules = await repo.rules_of(db, rule_set.id)
        categories = await categories_of(db, rule_set.id)
    own_key = {c.id: c.key for c in categories}
    return RuleSetOut(
        version=rule_set.version,
        note=rule_set.note,
        created_by=rule_set.created_by,
        created_at=rule_set.created_at,
        categories=[
            CategoryIo(key=c.key, name_el=c.name_el, name_en=c.name_en) for c in categories
        ],
        rules=[RuleIo.of(r, own_key) for r in rules],
    )


@router.get("/versions")
async def list_versions(sm: Sm, _: Reader) -> list[VersionOut]:
    async with sm() as db:
        rows = await repo.versions(db)
    return [
        VersionOut(version=r.version, note=r.note, created_by=r.created_by, created_at=r.created_at)
        for r in rows
    ]


@router.post("/preview", responses={409: {}, 422: {}})
async def preview_rules(body: RulesPreviewIn, sm: Sm, _: Editor) -> RulesPreviewOut:
    _categories(body)
    rules = _engine_rules(body)
    async with sm() as db:
        run = await repo.published_run(db, first_day(body.period))
        if run is None:
            raise Problem(
                status.HTTP_409_CONFLICT, f"{body.period} has no published run to preview against"
            )
        result = await repo.preview(db, run, rules)
    return RulesPreviewOut(
        run_id=result.run_id,
        moves=[RuleMoveOut(from_outcome=a, to_outcome=b, devices=n) for a, b, n in result.moves()],
        devices=[
            MovedDeviceOut(
                device_key=m.device_key, from_outcome=m.from_outcome, to_outcome=m.to_outcome
            )
            for m in result.devices[:PREVIEW_DEVICES_MAX]
        ],
        kpis_before=result.kpis_before,  # type: ignore[arg-type]
        kpis_after=result.kpis_after,  # type: ignore[arg-type]
        categories=[
            CategoryDevicesOut(key=key, before=before, after=after)
            for key, before, after in result.categories
        ],
    )


@router.post("", status_code=status.HTTP_201_CREATED, responses={409: {}, 422: {}})
async def save_rules(body: SaveIn, sm: Sm, user: Editor, origin: Origin) -> RulesSavedOut:
    categories = _categories(body)
    _engine_rules(body)
    new = [
        repo.NewRule(
            r.category,
            r.tested(),
            _day(r.valid_from),
            _day(r.valid_to),
            r.note,
            r.own_category,
            r.applies_to,
        )
        for r in body.rules
    ]
    async with sm.begin() as db:
        try:
            rule_set = await repo.save_version(
                db, body.base_version, body.note, categories, new, user.id
            )
        except repo.StaleVersion as exc:
            raise Problem(status.HTTP_409_CONFLICT, str(exc)) from None
        await audit.record(
            db,
            actor_id=user.id,
            action="rules.save",
            entity="rule_set",
            entity_id=rule_set.id,
            after=audit.snapshot(rule_set) | {"rules": len(new), "categories": len(categories)},
            origin=origin,
        )
    return RulesSavedOut(version=rule_set.version)
