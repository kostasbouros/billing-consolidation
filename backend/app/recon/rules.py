"""Classification rules for 3DT-only devices (plan section 2, step 4), matched on the 3DT company.

The rules start as five .txt files in default_rules/, which the seed loads into the database:
one entry per line, with '#' comments and blank lines skipped.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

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


@dataclass(frozen=True)
class Pattern:
    regex: re.Pattern[str]
    category: Category
    valid_from: Period | None = None
    valid_to: Period | None = None

    @classmethod
    def compile(
        cls,
        text: str,
        category: Category,
        *,
        valid_from: Period | None = None,
        valid_to: Period | None = None,
    ) -> "Pattern":
        # Standby (STBY_PAT) is matched on the upper-cased name, so its patterns are case-sensitive.
        flags = 0 if category is Category.STANDBY else re.IGNORECASE
        return cls(re.compile(text, flags), category, valid_from, valid_to)

    def applies_in(self, period: Period) -> bool:
        after_start = self.valid_from is None or period >= self.valid_from
        before_end = self.valid_to is None or period <= self.valid_to
        return after_start and before_end

    def matches(self, company: str) -> bool:
        name = company.strip()
        if self.category is Category.STANDBY:
            return self.regex.match(name.upper()) is not None
        return self.regex.search(name) is not None


@dataclass(frozen=True)
class RuleSet:
    disregarded: frozenset[str]  # upper-cased, trimmed company names
    patterns: Mapping[Category, tuple[Pattern, ...]] = field(default_factory=dict)

    def is_disregarded(self, company: str) -> bool:
        return company.strip().upper() in self.disregarded

    def classify(self, company: str, period: Period) -> Category | None:
        """The first category, in Category order, with a pattern that matches in this period."""
        for category in Category:
            for pattern in self.patterns.get(category, ()):
                if pattern.applies_in(period) and pattern.matches(company):
                    return category
        return None


DISREGARD = "disregard"


@dataclass(frozen=True)
class RuleEntry:
    """One rule as stored: a category (a Category value or 'disregard'), its place within the
    category, the pattern text and the periods it applies in."""

    category: str
    position: int
    text: str
    valid_from: Period | None = None
    valid_to: Period | None = None
    source: str = ""  # where it came from, for error messages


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


def build_rule_set(entries: list[RuleEntry]) -> RuleSet:
    """An invalid regex raises ValueError naming where the entry came from."""
    ordered = sorted(entries, key=lambda e: e.position)
    disregarded = frozenset(e.text.upper() for e in ordered if e.category == DISREGARD)
    patterns: dict[Category, tuple[Pattern, ...]] = {}
    for category in Category:
        compiled: list[Pattern] = []
        for entry in (e for e in ordered if e.category == category.value):
            try:
                compiled.append(
                    Pattern.compile(
                        entry.text,
                        category,
                        valid_from=entry.valid_from,
                        valid_to=entry.valid_to,
                    )
                )
            except re.error as exc:
                raise ValueError(f"{entry.source}: invalid pattern: {exc}") from exc
        patterns[category] = tuple(compiled)
    return RuleSet(disregarded=disregarded, patterns=patterns)


def load_rule_files(directory: Path) -> RuleSet:
    """Read the five rule files; an invalid regex raises ValueError naming the file and line."""
    return build_rule_set(read_rule_files(directory))
