"""Applied migrations are never edited (CLAUDE.md). Each migration file on main is listed in
alembic/applied_migrations.json with its SHA-256; a change, a removal or an unlisted file fails.

Adding a migration: write it, review it, then add its line to the JSON in the same commit.
"""

import hashlib
import json
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"
LEDGER = BACKEND / "alembic" / "applied_migrations.json"


def _sha256(path: Path) -> str:
    # Line endings are normalised so a Windows checkout gives the same digest as CI.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _ledger() -> dict[str, str]:
    data: dict[str, str] = json.loads(LEDGER.read_text(encoding="utf-8"))
    return data


def test_every_listed_migration_is_unchanged() -> None:
    for name, digest in _ledger().items():
        path = VERSIONS / name
        assert path.exists(), f"applied migration {name} was removed; add a new one instead"
        assert _sha256(path) == digest, (
            f"applied migration {name} was edited; revert it and add a new migration instead"
        )


def test_every_migration_file_is_listed() -> None:
    files = {p.name for p in VERSIONS.glob("*.py")}
    unlisted = sorted(files - set(_ledger()))
    assert not unlisted, f"add these migrations to {LEDGER.name}: {unlisted}"
