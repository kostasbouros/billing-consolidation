# CLAUDE.md

Universal rules come from `~/.claude/CLAUDE.md`. This file holds only what is true of THIS project:
the Billing Consolidation Portal (G4S Mobility). The plan is `docs/implementation_plan_v2.1.md`.
`docs/implementation_plan_v2.md` is the superseded original; never edit it.

## Commands
- Test (fast tier, run on every change and by the Stop hook): `python -m pytest -q backend/tests/unit`
- Not set up yet, added in Phase 0: build, run, lint (`ruff`, `mypy`), front-end tests, `docker compose up`.
- Slow or costly checks (ask first): `pytest -m real_data` (real files in `data/`, owner's machine only), Postgres/API tests needing Docker.

## Architecture
- `backend/app/recon`: the reconciliation engine. Pure Python, with no DB or HTTP imports. Takes parsed rows and a rule set, returns results. Tested without Postgres.
- `backend/app/imports`: profiles, detection and the three parsers. IMEI, SERIAL, SIM and Identifier are always read as text.
- `backend/app/db`: all DB access, through SQLAlchemy. No raw SQL in routers.
- `backend/app/api/v1`: routers. Every endpoint declares its permission with `Depends(require("..."))`.
- `frontend/src/api`: generated client, the only way the front end calls the API. Run `npm run gen:api` after changing a schema.

## Rules
- Work one phase at a time, in the v2.1 order: engine first (Phases 1-2) before the DB and API. Why: the numbers are the biggest risk.
- Device key: trim, upper-case, remove all whitespace. Match on it before anything else. Why: IMEI = SERIAL is the only reliable link.
- Read every AX sheet and de-duplicate on (Συμφωνία, Αρ.Γρ.) before loading. Why: reading only the first sheet produced about 6,800 false unexplained devices.
- Golden values are worked out by hand, never copied from engine output or from `monthly_recon.py` (wrong on multi-sheet files). A changed golden value needs the owner's approval, in the same commit as the change, with the reason. Why: otherwise the tests prove nothing.
- No euro fields (cost, price, totals) before Phase 9 (ADR 0001).
- Add a dependency only after approval, at the start of the phase that needs it.
- Never hand-edit an Alembic migration that has been applied; add a new one. Why: deny rules can't tell applied files from new ones, so Phase 3 adds a checksum test for this.

## Data
- Real source files (3DT invoice, AX agreements, unit listing) hold personal data. They live only in `data/` on the owner's machine: git-ignored, and Claude is denied from reading it. Never commit `.xlsx`, `.xls` or `.csv` outside `backend/tests/fixtures/`.
- Fixtures are anonymised: IMEIs, names, SIMs and plates are replaced.
- Never log IMEIs, SIMs, plates or customer names at INFO level or above.
- Retention is 24 months for files and for rows that name people.

## Decisions
- 2026-12-20: Plan v2 reviewed; v2.1 written. Decisions are in `docs/decisions/` 0001-0006: no euros until Phase 9; ended AX lines get their own outcome; G4S units get their own category; hosting is open; local sign-in without MFA (MFA for Administrator open); per-user dashboards.
- 2026-12-20: Python 3.13 for CI and the dev container. The local interpreter is 3.14 until the uv virtual environment exists.
