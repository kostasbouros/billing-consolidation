"""Build anonymised fixtures from the real source files. The owner runs this; Claude never does.

    cd backend
    ANONYMISE_SECRET=... uv run python -m tools.anonymise \\
        --invoice "../data/Mobility Invoice_27032.xlsx" \\
        --ax "../data/12.Συμφωνίες 14-12-2026.xlsx" \\
        --units "../data/Mobility Units - 26_11_2026.xlsx" \\
        --rules ../data/rules_a.txt --rules ../data/rules_b.txt \\
        --out tests/fixtures

What it does:
- Picks about `size` devices, up to `per_stratum` from each case the engine must handle
  (matched, 3DT only, AX only, ended line, G4S, duplicates, ...), with a fixed seed.
- Keeps every row of the chosen devices in all three files, plus a few rows with no key.
- Replaces identifiers with HMAC(secret, value), shaped like the original, so the same real
  value becomes the same fake one in every file and run. No mapping is stored anywhere.
- Plates and unit names keep their form (Greek or Latin letters, spaces, brackets), and
  the same vehicle key gives the same fake key, so vehicle matching still works.
- Companies become 'Company XXXXXX', except G4S and names that match a rule pattern,
  which are kept so the rules still fire. Kept names are printed for review.
- Columns that are not imported (euro, email, staff, unknown) are blanked; headers stay.

The output still needs the owner's review before anyone else reads or commits it.
"""

import argparse
import hashlib
import hmac
import os
import random
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from app.imports.invoice import period_from_sheet_name
from app.imports.keys import GREEK_TO_LATIN, device_key, vehicle_key
from app.imports.profiles import AX, INVOICE_3DT, UNIT_LISTING, Profile
from app.imports.table import header_names, read_sheet
from app.imports.workbook import Sheet, read_workbook

MIN_SECRET_BYTES = 16
DISREGARDED = {"G4S", "G4S DEMO COMPANY"}
NO_END = date(1900, 1, 1)
LOOK_ALIKE = "ABEZHIKMNOPTYX"
LATIN_TO_GREEK = {latin: greek for greek, latin in zip("ΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", LOOK_ALIKE, strict=True)}
BRACKETS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
KEYLESS_ROWS = 3  # rows without a usable key kept per sheet

# Order matters: rarer cases first, so they get their quota before the common ones.
STRATA = (
    "ended_line",
    "g4s",
    "duplicate_identifier",
    "duplicate_ax_key",
    "multi_customer",
    "both_ax_sheets",
    "vehicle_in_ax_3dt_only",
    "invoiced_not_in_listing",
    "active_unbilled",
    "inactive_unit",
    "ax_only",
    "3dt_only",
    "matched",
)


def _is_greek(ch: str) -> bool:
    return "\u0370" <= ch <= "\u03ff" or "\u1f00" <= ch <= "\u1fff"


class Faker:
    """Deterministic fakes from HMAC-SHA256(secret, namespace + value)."""

    def __init__(self, secret: bytes) -> None:
        self._secret = secret

    def _numbers(self, namespace: str, value: str) -> Iterator[int]:
        counter = 0
        while True:
            msg = f"{namespace}\x00{value}\x00{counter}".encode()
            yield from hmac.new(self._secret, msg, hashlib.sha256).digest()
            counter += 1

    def digits(self, namespace: str, value: str, n: int) -> str:
        stream = self._numbers(namespace, value)
        return "".join(str(next(stream) % 10) for _ in range(n))

    def token(self, namespace: str, value: str) -> str:
        msg = f"{namespace}\x00{value}".encode()
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()[:6].upper()

    def shaped(self, namespace: str, key: str, template: str) -> str:
        """A fake for `key`, written in the shape of `template`, character by character.

        Digits stay digits; letters become look-alike letters, Greek where the original is
        Greek, lower case where it is lower case; everything else is kept.
        """
        stream = self._numbers(namespace, key)
        out = []
        for ch in template:
            if ch.isdigit():
                out.append(str(next(stream) % 10))
            elif ch.isalpha():
                fake = LOOK_ALIKE[next(stream) % len(LOOK_ALIKE)]
                if _is_greek(ch):
                    fake = LATIN_TO_GREEK[fake]
                out.append(fake.lower() if ch.islower() else fake)
            else:
                out.append(ch)
        return "".join(out)


@dataclass
class Report:
    strata: dict[str, tuple[int, int]] = field(default_factory=dict)  # selected, available
    devices: int = 0
    rows: dict[str, int] = field(default_factory=dict)
    kept_names: list[str] = field(default_factory=list)
    blanked_columns: dict[str, list[str]] = field(default_factory=dict)


class Anonymiser:
    def __init__(self, secret: bytes, rule_patterns: Sequence[str]) -> None:
        self.fake = Faker(secret)
        self.rules = [_compile(p) for p in rule_patterns]
        self.kept_names: set[str] = set()

    def key(self, namespace: str, value: object) -> object:
        """IMEI, SERIAL, Identifier or SIM: same type and length, digits stay digits."""
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, float):
            if not value.is_integer():
                return None
            fake = self._key_text(namespace, str(int(value)))
            return float(fake)
        if isinstance(value, int):
            return int(self._key_text(namespace, str(value)))
        text = str(value)
        if not text.strip():
            return value
        lead = text[: len(text) - len(text.lstrip())]
        trail = text[len(text.rstrip()) :]
        return lead + self._key_text(namespace, device_key(text)) + trail

    def _key_text(self, namespace: str, key: str) -> str:
        if key.isdigit():
            prefix = "99" if len(key) > 4 else ""
            return prefix + self.fake.digits(namespace, key, len(key) - len(prefix))
        return self.fake.shaped(namespace, key, key)

    def vehicle(self, value: object) -> object:
        """Plate or unit name: outside and inside brackets are mapped separately by key."""
        if value is None:
            return None
        text = str(value)
        chars = list(text)
        inside = [m.span() for m in BRACKETS.finditer(text)]
        in_brackets = {i for start, end in inside for i in range(start, end)}
        groups = [[i for i in range(len(text)) if i not in in_brackets]]
        groups += [list(range(start, end)) for start, end in inside]
        for positions in groups:
            template = "".join(text[i] for i in positions)
            key = "".join(ch for ch in template.upper().translate(GREEK_TO_LATIN) if ch.isalnum())
            for i, ch in zip(positions, self.fake.shaped("vehicle", key, template), strict=True):
                chars[i] = ch
        return "".join(chars)

    def company(self, value: object) -> object:
        if value is None or not str(value).strip():
            return value
        text = str(value)
        name = " ".join(text.upper().split())
        if name in DISREGARDED or any(r.search(text) for r in self.rules):
            self.kept_names.add(text.strip())
            return value
        return f"Company {self.fake.token('company', name)}"

    def tokens(self, prefix: str, namespace: str) -> Callable[[object], object]:
        def replace(value: object) -> object:
            if value is None or not str(value).strip():
                return value
            return f"{prefix} {self.fake.token(namespace, str(value).strip().upper())}"

        return replace

    def code(self, prefix: str, namespace: str, n: int) -> Callable[[object], object]:
        def replace(value: object) -> object:
            if value is None or not str(value).strip():
                return value
            return prefix + self.fake.digits(namespace, str(value).strip().upper(), n)

        return replace

    def policies(self) -> dict[str, dict[str, Callable[[object], object]]]:
        """Per source: header -> replacement. Kept columns not listed are copied unchanged."""

        def device(value: object) -> object:
            return self.key("device", value)

        def sim(value: object) -> object:
            return self.key("sim", value)

        customer = self.code("C", "customer", 6)
        return {
            "invoice_3dt": {
                "Unit Name": self.vehicle,
                "IMEI": device,
                "Company": self.company,
            },
            "ax": {
                "Κωδ Σύμβασης": self.code("K", "contract", 8),
                "Έργο Όνομα": self.tokens("Project", "project"),
                "Κωδ.Πελ.": customer,
                "Κωδ.Πελ.Τιμ.": customer,
                "Πελάτης Τιμολόγησης": self.company,
                "Συμφωνία": self.code("AG", "agreement", 8),
                "Job Number": self.code("J", "job", 8),
                "Περιγραφή (1)": self.vehicle,
                "Αριθμός οχήματος": self.vehicle,
                "SERIAL": device,
                "SIM": sim,
                "Κωδ.Τελ.Τιμ.": self.code("INV", "invoice_code", 8),
                "Διευθυντής": self.tokens("Manager", "manager"),
            },
            "unit_listing": {
                "Company": self.company,
                "Unit Name": self.vehicle,
                "Unit Group": self.tokens("Group", "unit_group"),
                "Identifier": device,
                "Unit SIM": sim,
                "Tags": self.tokens("Tag", "tags"),
                "Product Info": self.tokens("Info", "product_info"),
            },
        }


def _compile(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error:
        return re.compile(re.escape(pattern), re.IGNORECASE)


def read_rule_patterns(paths: Sequence[Path]) -> list[str]:
    """One pattern per line; blank lines and lines starting with # are skipped."""
    patterns = []
    for path in paths:
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            if raw.strip() and not raw.lstrip().startswith("#"):
                patterns.append(raw.strip())
    return patterns


# ---- choosing rows ----------------------------------------------------------------------

Rows = list[tuple[int, dict[str, Any]]]


@dataclass
class Parsed:
    invoice: Rows
    ax: dict[str, Rows]
    units: Rows
    key_issue_rows: dict[str, set[int]]  # sheet -> rows whose key cell could not be read
    period_start: date | None


def _parse(invoice: list[Sheet], ax: list[Sheet], units: list[Sheet]) -> Parsed:
    inv_rows, inv_issues = read_sheet(INVOICE_3DT, invoice[0], file_name="invoice")
    ax_rows: dict[str, Rows] = {}
    issues = list(inv_issues)
    for sheet in ax:
        ax_rows[sheet.name], sheet_issues = read_sheet(AX, sheet, file_name="ax")
        issues += sheet_issues
    unit_rows, unit_issues = read_sheet(UNIT_LISTING, units[0], file_name="units", tz=UTC)
    issues += unit_issues
    bad: dict[str, set[int]] = defaultdict(set)
    for issue in issues:
        if issue.code.startswith("key_") and issue.sheet is not None and issue.row is not None:
            bad[issue.sheet].add(issue.row)
    period = period_from_sheet_name(invoice[0].name)
    start = date(int(period[:4]), int(period[5:]), 1) if period else None
    return Parsed(inv_rows, ax_rows, unit_rows, bad, start)


def _name(value: object) -> str:
    return " ".join(str(value or "").upper().split())


def strata(p: Parsed) -> dict[str, set[str]]:
    inv: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for _, v in p.invoice:
        if v["imei"]:
            inv[device_key(v["imei"])].append(v)
    ax: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    line_keys: dict[tuple[str, str], int] = defaultdict(int)
    plates: set[str] = set()
    for sheet, rows in p.ax.items():
        for _, v in rows:
            if v["agreement"] and v["line_no"]:
                line_keys[(v["agreement"], v["line_no"])] += 1
            if v["vehicle_plate"] and (vk := vehicle_key(v["vehicle_plate"])):
                plates.add(vk)
            if v["serial"]:
                ax[device_key(v["serial"])].append((sheet, v))
    units: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for _, v in p.units:
        if v["identifier"]:
            units[device_key(v["identifier"])].append(v)

    def ended(v: dict[str, Any]) -> bool:
        end = v["service_end"]
        return bool(p.period_start and end and end != NO_END and end < p.period_start)

    def vehicle_in_ax(rows: list[dict[str, Any]]) -> bool:
        for v in rows:
            name = str(v["unit_name"] or "")
            for candidate in (name, BRACKETS.sub("", name)):
                if (vk := vehicle_key(candidate)) and vk in plates:
                    return True
        return False

    i, a, u = set(inv), set(ax), set(units)
    three_only = i - a
    return {
        "matched": i & a,
        "3dt_only": three_only,
        "ax_only": a - i,
        "both_ax_sheets": {k for k, rows in ax.items() if len({s for s, _ in rows}) > 1},
        "ended_line": {k for k, rows in ax.items() if any(ended(v) for _, v in rows)},
        "g4s": {
            k
            for k, rows in [*inv.items(), *units.items()]
            if any(_name(v["company"]) in DISREGARDED for v in rows)
        },
        "duplicate_identifier": {k for k, rows in units.items() if len(rows) > 1},
        "inactive_unit": {
            k for k, rows in units.items() if any(_name(v["status"]) == "INACTIVE" for v in rows)
        },
        "invoiced_not_in_listing": i - u,
        "active_unbilled": {
            k
            for k, rows in units.items()
            if k not in i and k not in a and any(_name(v["status"]) == "ACTIVE" for v in rows)
        },
        "multi_customer": {
            k
            for k, rows in ax.items()
            if len({v["billing_customer_code"] for _, v in rows if v["billing_customer_code"]}) > 1
        },
        "duplicate_ax_key": {
            k
            for k, rows in ax.items()
            if any(line_keys[(v["agreement"], v["line_no"])] > 1 for _, v in rows)
        },
        "vehicle_in_ax_3dt_only": {k for k in three_only if vehicle_in_ax(inv[k])},
    }


def choose(
    groups: dict[str, set[str]], *, seed: int, size: int, per_stratum: int
) -> tuple[set[str], dict[str, tuple[int, int]]]:
    rng = random.Random(seed)  # noqa: S311  # sampling must repeat; secrecy comes from HMAC
    chosen: set[str] = set()
    for name in STRATA:
        have = len(groups[name] & chosen)
        candidates = sorted(groups[name] - chosen)
        chosen |= set(rng.sample(candidates, max(0, min(per_stratum - have, len(candidates)))))
    every = set().union(*groups.values())
    pool = sorted(every - chosen)
    chosen |= set(rng.sample(pool, max(0, min(size - len(chosen), len(pool)))))
    counts = {name: (len(groups[name] & chosen), len(groups[name])) for name in STRATA}
    return chosen, counts


def _rows_to_keep(
    rows: Rows, key_field: str, chosen: set[str], bad: set[int], rng: random.Random
) -> set[int]:
    keep = {r for r, v in rows if v[key_field] and device_key(v[key_field]) in chosen}
    keyless = sorted(r for r, v in rows if not v[key_field] and r not in bad)
    keep |= set(rng.sample(keyless, min(KEYLESS_ROWS, len(keyless))))
    bad_rows = sorted(bad & {r for r, _ in rows})
    keep |= set(rng.sample(bad_rows, min(KEYLESS_ROWS, len(bad_rows))))
    return keep


# ---- writing ----------------------------------------------------------------------------


def _write(
    path: Path,
    sheets: list[Sheet],
    profile: Profile,
    keep_rows: dict[str, set[int]],
    policy: dict[str, Callable[[object], object]],
) -> tuple[int, list[str]]:
    kept_headers = {c.header for c in profile.columns}
    wb = Workbook()
    wb.remove(wb.active)
    written = 0
    blanked: list[str] = []
    for sheet in sheets:
        if sheet.name not in keep_rows:
            continue
        ws = wb.create_sheet(sheet.name)
        header_at = profile.header_row - 1
        names = header_names(sheet.rows[header_at]) if len(sheet.rows) > header_at else []
        actions: list[Callable[[object], object] | None] = []
        for name in names:
            if name in policy:
                actions.append(policy[name])
            elif name in kept_headers:
                actions.append(lambda v: v)
            else:
                actions.append(None)
                if name is not None and name not in blanked:
                    blanked.append(name)
        for row in sheet.rows[: profile.header_row]:
            ws.append(list(row))
        for row_no, row in enumerate(
            sheet.rows[profile.header_row :], start=profile.header_row + 1
        ):
            if row_no not in keep_rows[sheet.name]:
                continue
            out = []
            for pos, value in enumerate(row):
                action = actions[pos] if pos < len(actions) else None
                out.append(action(value) if action is not None else None)
            ws.append(out)
            written += 1
    wb.save(path)
    return written, blanked


def anonymise(
    invoice: Path,
    ax: Path,
    units: Path,
    out_dir: Path,
    *,
    secret: bytes,
    seed: int = 2026,
    size: int = 200,
    per_stratum: int = 10,
    rule_patterns: Sequence[str] = (),
) -> Report:
    inv_sheets, ax_sheets, unit_sheets = (read_workbook(p) for p in (invoice, ax, units))
    parsed = _parse(inv_sheets, ax_sheets, unit_sheets)
    chosen, counts = choose(strata(parsed), seed=seed, size=size, per_stratum=per_stratum)
    rng = random.Random(seed)  # noqa: S311  # sampling must repeat; secrecy comes from HMAC
    bad = parsed.key_issue_rows

    inv_sheet, unit_sheet = inv_sheets[0].name, unit_sheets[0].name
    keep = {
        "invoice_3dt": {
            inv_sheet: _rows_to_keep(parsed.invoice, "imei", chosen, bad[inv_sheet], rng)
        },
        "ax": {
            name: _rows_to_keep(rows, "serial", chosen, bad[name], rng)
            for name, rows in parsed.ax.items()
        },
        "unit_listing": {
            unit_sheet: _rows_to_keep(parsed.units, "identifier", chosen, bad[unit_sheet], rng)
        },
    }
    anon = Anonymiser(secret, rule_patterns)
    policies = anon.policies()
    out_dir.mkdir(parents=True, exist_ok=True)
    report = Report(strata=counts, devices=len(chosen))
    for profile, sheets in (
        (INVOICE_3DT, inv_sheets),
        (AX, ax_sheets),
        (UNIT_LISTING, unit_sheets),
    ):
        rows, blanked = _write(
            out_dir / f"{profile.source}.xlsx",
            sheets,
            profile,
            keep[profile.source],
            policies[profile.source],
        )
        report.rows[profile.source] = rows
        report.blanked_columns[profile.source] = blanked
    report.kept_names = sorted(anon.kept_names)
    return report


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--invoice", type=Path, required=True)
    parser.add_argument("--ax", type=Path, required=True)
    parser.add_argument("--units", type=Path, required=True)
    parser.add_argument("--rules", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path, default=Path("tests/fixtures"))
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--size", type=int, default=200)
    parser.add_argument("--per-stratum", type=int, default=10)
    args = parser.parse_args(argv)

    secret = os.environ.get("ANONYMISE_SECRET", "").encode()
    if len(secret) < MIN_SECRET_BYTES:
        raise SystemExit(f"Set ANONYMISE_SECRET to at least {MIN_SECRET_BYTES} characters.")

    report = anonymise(
        args.invoice,
        args.ax,
        args.units,
        args.out,
        secret=secret,
        seed=args.seed,
        size=args.size,
        per_stratum=args.per_stratum,
        rule_patterns=read_rule_patterns(args.rules),
    )
    print(f"Devices chosen: {report.devices}")
    print("Stratum                      chosen / available")
    for name, (got, available) in report.strata.items():
        print(f"  {name:<26} {got:>6} / {available}")
    print("Rows written:", ", ".join(f"{k} {v}" for k, v in report.rows.items()))
    for source, columns in report.blanked_columns.items():
        if columns:
            print(f"Blanked columns in {source}: {', '.join(columns)}")
    print("Company names kept unchanged (rule or disregard matches); check each one:")
    for name in report.kept_names:
        print(f"  {name}")
    print(f"Written to {args.out}. Review the files before anyone else reads or commits them.")


if __name__ == "__main__":
    main(sys.argv[1:])
