"""Classification rules for 3DT-only devices (plan section 2, step 4). A rule is one or more
conditions, each on a field of the device: its 3DT company, customer, product and so on.

The rules start as five .txt files in default_rules/, which the seed loads into the database:
one entry per line, with '#' comments and blank lines skipped.
"""

import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.imports.keys import device_key
from app.recon.period import Period


class Category(StrEnum):
    """Rule categories, in the order they are tried."""

    ROUTES = "routes"
    TEMPLATE = "template"
    STANDBY = "standby"
    ONCE = "once"


RULE_FILES: Mapping[Category, str] = {
    Category.ROUTES: "invoiced_through_routes.txt",
    Category.TEMPLATE: "templates.txt",
    Category.STANDBY: "standby_patterns.txt",
    Category.ONCE: "invoiced_once.txt",
}
DISREGARDED_FILE = "disregarded_companies.txt"
# The rule files shipped with the app; the seed loads them into rule_set version 1.
DEFAULT_RULES_DIR = Path(__file__).parent / "default_rules"


FieldName = Literal[
    "3dt_company",
    "customer",
    "product",
    "ax_product",
    "service",
    "unit_group",
    "tags",
    "unit_status",
    "distributor_region",
    "serial",
    "3dt_serial",
    "ax_serial",
]
COMPANY: FieldName = "3dt_company"
SERIALS: frozenset[FieldName] = frozenset({"serial", "3dt_serial", "ax_serial"})
MAX_SERIALS = 1000  # in one list
Op = Literal["is", "contains", "starts_with", "pattern", "one_of"]
# What the rules can test of one device; a missing field, or an empty value, is no value.
Facts = Mapping[FieldName, tuple[str, ...]]


def company_facts(company: str | None) -> Facts:
    return {COMPANY: (company,)} if company else {}


@lru_cache(maxsize=65536)  # the same few thousand names are compared with every rule
def fold(text: str) -> str:
    """For comparing: without accents, in one case, runs of spaces made one."""
    letters = unicodedata.normalize("NFD", text)
    plain = "".join(c for c in letters if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


@dataclass(frozen=True)
class Condition:
    field: FieldName
    op: Op
    value: str


# A long number as Excel shortens it, 3.56938E+14 or 3,56938E+14, anywhere in the text: looked for
# before a list is split, because a comma also separates.
_SHORTENED = re.compile(r"(?:^|[\s,;])[+-]?\d(?:[.,]\d+)?[eE][+-]\d+(?=$|[\s,;])")


def _serial_test(condition: Condition) -> Callable[[Facts], bool]:
    """Serials are compared as devices are matched. The facts hold device keys already."""
    name, op = condition.field, condition.op
    if _SHORTENED.search(condition.value):
        raise ValueError("a serial number was shortened by Excel; paste it as text")
    parts = re.split(r"[\n,;\t]", condition.value) if op == "one_of" else [condition.value]
    wanted = frozenset(key for part in parts if (key := device_key(part)))
    if not wanted:
        raise ValueError("a condition has an empty value")
    if len(wanted) > MAX_SERIALS:
        raise ValueError(f"a list has more than {MAX_SERIALS} serial numbers")
    if op in ("is", "one_of"):
        return lambda facts: not wanted.isdisjoint(facts.get(name, ()))
    (part,) = wanted
    if op == "contains":
        return lambda facts: any(part in key for key in facts.get(name, ()))
    return lambda facts: any(key.startswith(part) for key in facts.get(name, ()))


def _test(condition: Condition, category: Category | None) -> Callable[[Facts], bool]:
    """Whether a device meets the condition. ValueError (re.error for a bad pattern) if the
    condition cannot work."""
    name, op = condition.field, condition.op
    if op == "pattern":
        if name != COMPANY:
            raise ValueError("a pattern can only test the 3DT company")
        if not condition.value:  # it would match every device
            raise ValueError("a condition has an empty value")
        # Standby (STBY_PAT) is matched on the upper-cased name, so its patterns are case-sensitive.
        if category is Category.STANDBY:
            upper = re.compile(condition.value)
            return lambda facts: upper.match(_company(facts).upper()) is not None
        regex = re.compile(condition.value, re.IGNORECASE)
        # Own categories also reach AX only devices, which have no company: an empty value never
        # matches. The built-in ones keep testing it as an empty name, as they always did.
        if category is None:
            return lambda facts: bool(_company(facts)) and bool(regex.search(_company(facts)))
        return lambda facts: regex.search(_company(facts)) is not None
    if name in SERIALS:
        return _serial_test(condition)
    if op == "one_of":
        raise ValueError("a list can only test a serial number")
    wanted = fold(condition.value)
    if not wanted:
        raise ValueError("a condition has an empty value")
    compare: Callable[[str], bool]
    if op == "is":
        compare = wanted.__eq__
    elif op == "contains":

        def compare(text: str) -> bool:
            return wanted in text
    else:

        def compare(text: str) -> bool:
            return text.startswith(wanted)

    return lambda facts: any(compare(fold(v)) for v in facts.get(name, ()))


def _company(facts: Facts) -> str:
    """A built-in category's pattern also tests a device without a company, as an empty name."""
    return next(iter(facts.get(COMPANY, ())), "").strip()


def _tests(
    conditions: Sequence[Condition], category: Category | None
) -> tuple[Callable[[Facts], bool], ...]:
    if not conditions:
        raise ValueError("a rule has no condition")
    return tuple(_test(c, category) for c in conditions)


@dataclass(frozen=True, kw_only=True)
class _Rule:
    """A device must meet every condition."""

    conditions: tuple[Condition, ...]
    tests: tuple[Callable[[Facts], bool], ...] = field(compare=False, repr=False)
    valid_from: Period | None = None
    valid_to: Period | None = None

    def matches_in(self, period: Period, facts: Facts) -> bool:
        after_start = self.valid_from is None or period >= self.valid_from
        before_end = self.valid_to is None or period <= self.valid_to
        return after_start and before_end and self.matches(facts)

    def matches(self, facts: Facts) -> bool:
        return all(test(facts) for test in self.tests)


@dataclass(frozen=True, kw_only=True)
class Pattern(_Rule):
    """A rule of a built-in category."""

    category: Category

    @classmethod
    def of(
        cls,
        category: Category,
        conditions: Sequence[Condition],
        *,
        valid_from: Period | None = None,
        valid_to: Period | None = None,
    ) -> "Pattern":
        return cls(
            category=category,
            conditions=tuple(conditions),
            tests=_tests(conditions, category),
            valid_from=valid_from,
            valid_to=valid_to,
        )

    @classmethod
    def compile(
        cls,
        text: str,
        category: Category,
        *,
        valid_from: Period | None = None,
        valid_to: Period | None = None,
    ) -> "Pattern":
        """A rule with one pattern on the 3DT company."""
        condition = Condition(COMPANY, "pattern", text)
        return cls.of(category, [condition], valid_from=valid_from, valid_to=valid_to)


# no_match: Unexplained, AX only, or an Active unit on neither side. td_only: Unexplained only.
AppliesTo = Literal["all", "no_match", "td_only"]


@dataclass(frozen=True, kw_only=True)
class OwnRule(_Rule):
    """A rule of a category that users made, for the devices that applies_to names."""

    applies_to: AppliesTo

    @classmethod
    def of(
        cls,
        conditions: Sequence[Condition],
        *,
        applies_to: AppliesTo,
        valid_from: Period | None = None,
        valid_to: Period | None = None,
    ) -> "OwnRule":
        return cls(
            conditions=tuple(conditions),
            tests=_tests(conditions, None),
            applies_to=applies_to,
            valid_from=valid_from,
            valid_to=valid_to,
        )

    def reaches(self, *, has_match: bool, on_invoice: bool) -> bool:
        if self.applies_to == "all":
            return True
        return not has_match and (on_invoice or self.applies_to == "no_match")


@dataclass(frozen=True)
class OwnCategory:
    key: str  # never changes, unlike the names people see
    rules: tuple[OwnRule, ...]


@dataclass(frozen=True)
class RuleSet:
    disregarded: frozenset[str]  # upper-cased, trimmed company names
    patterns: Mapping[Category, tuple[Pattern, ...]] = field(default_factory=dict)
    own: tuple[OwnCategory, ...] = ()  # in the order they are tried

    def is_disregarded(self, company: str) -> bool:
        return company.strip().upper() in self.disregarded

    def uses(self, name: FieldName) -> bool:
        """Whether a rule tests this field."""
        rules = [p for patterns in self.patterns.values() for p in patterns]
        own = [r for category in self.own for r in category.rules]
        return any(c.field == name for rule in (*rules, *own) for c in rule.conditions)

    def classify(self, facts: Facts, period: Period) -> Category | None:
        """The first category, in Category order, with a rule that matches in this period."""
        for category in Category:
            if any(p.matches_in(period, facts) for p in self.patterns.get(category, ())):
                return category
        return None

    def own_category(
        self, facts: Facts, period: Period, *, has_match: bool, on_invoice: bool
    ) -> str | None:
        """The key of the first own category with a rule that reaches this device."""
        for category in self.own:
            for rule in category.rules:
                if not rule.reaches(has_match=has_match, on_invoice=on_invoice):
                    continue
                if rule.matches_in(period, facts):
                    return category.key
        return None


DISREGARD = "disregard"
OWN = "own"  # the stored category of every rule in a category users made


@dataclass(frozen=True)
class RuleEntry:
    """One rule as stored: a category (a Category value, 'disregard' or 'own'), its place within the
    category, its conditions, or else the text of a company pattern, and the periods it applies
    in."""

    category: str
    position: int
    text: str
    valid_from: Period | None = None
    valid_to: Period | None = None
    source: str = ""  # where it came from, for error messages
    conditions: tuple[Condition, ...] = ()
    own_key: str | None = None  # with 'own': which category users made
    applies_to: AppliesTo = "all"  # with 'own'


def _entries(path: Path) -> list[tuple[int, str]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [
        (number, line.strip())
        for number, line in enumerate(lines, start=1)
        if line.strip() and not line.strip().startswith("#")
    ]


def read_rule_files(directory: Path) -> list[RuleEntry]:
    """The entries of the five rule files, in file order within each category."""
    files = {DISREGARD: DISREGARDED_FILE, **{c.value: f for c, f in RULE_FILES.items()}}
    return [
        RuleEntry(category, position, text, source=f"{file_name} line {number}")
        for category, file_name in files.items()
        for position, (number, text) in enumerate(_entries(directory / file_name), start=1)
    ]


def _disregarded(entry: RuleEntry) -> str:
    """An exact company name, as its lines are dropped before a device has any other field."""
    if entry.conditions:
        if len(entry.conditions) != 1 or (entry.conditions[0].field, entry.conditions[0].op) != (
            COMPANY,
            "is",
        ):
            raise ValueError(f"{entry.source}: a disregarded company is one exact 3DT company")
        return entry.conditions[0].value.upper()
    return entry.text.upper()


@contextmanager
def _naming(entry: RuleEntry) -> Iterator[None]:
    """A rule that cannot work raises ValueError naming where the entry came from."""
    try:
        yield
    except re.error as exc:
        raise ValueError(f"{entry.source}: invalid pattern: {exc}") from exc
    except ValueError as exc:
        raise ValueError(f"{entry.source}: {exc}") from exc


def _own(entries: list[RuleEntry], keys: Sequence[str]) -> tuple[OwnCategory, ...]:
    rules: dict[str, list[OwnRule]] = {key: [] for key in keys}
    for entry in entries:
        with _naming(entry):
            if entry.own_key not in rules:
                raise ValueError("its category is not in the list")
            rules[entry.own_key].append(
                OwnRule.of(
                    entry.conditions,
                    applies_to=entry.applies_to,
                    valid_from=entry.valid_from,
                    valid_to=entry.valid_to,
                )
            )
    return tuple(OwnCategory(key, tuple(own)) for key, own in rules.items())


def build_rule_set(entries: list[RuleEntry], own_keys: Sequence[str] = ()) -> RuleSet:
    """`own_keys`: the categories users made, in the order they are tried. A rule that cannot
    work raises ValueError naming where the entry came from."""
    ordered = sorted(entries, key=lambda e: e.position)
    disregarded = frozenset(_disregarded(e) for e in ordered if e.category == DISREGARD)
    patterns: dict[Category, tuple[Pattern, ...]] = {}
    for category in Category:
        compiled: list[Pattern] = []
        for entry in (e for e in ordered if e.category == category.value):
            with _naming(entry):
                compiled.append(
                    Pattern.of(
                        category,
                        entry.conditions or (Condition(COMPANY, "pattern", entry.text),),
                        valid_from=entry.valid_from,
                        valid_to=entry.valid_to,
                    )
                )
        patterns[category] = tuple(compiled)
    own = _own([e for e in ordered if e.category == OWN], own_keys)
    return RuleSet(disregarded=disregarded, patterns=patterns, own=own)


def load_rule_files(directory: Path) -> RuleSet:
    """Read the five rule files; an invalid regex raises ValueError naming the file and line."""
    return build_rule_set(read_rule_files(directory))
