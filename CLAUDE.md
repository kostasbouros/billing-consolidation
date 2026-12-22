# CLAUDE.md

Universal rules come from `~/.claude/CLAUDE.md`. This file holds only what is true of THIS project:
the Billing Consolidation Portal (G4S Mobility). The plan is `docs/implementation_plan_v2.1.md`.
`docs/implementation_plan_v2.md` is the superseded original; never edit it.

## Commands
- Backend commands run in `backend/` with uv (`uv sync` once).
- Test, fast tier (every change; the Stop hook runs it with `backend/.venv`): `uv run pytest -q tests/unit`
- Test, database tier (needs `docker compose up -d postgres`; local, no cost): `uv run pytest -q tests/api`
- Lint and types: `uv run ruff check app tests alembic`, `uv run ruff format app tests alembic`, `uv run mypy`
- Migrations: `uv run alembic upgrade head`; new one: `uv run alembic revision --autogenerate -m "..."`, then review it and add its file name and SHA-256 (CRLF read as LF) to `alembic/applied_migrations.json` in the same commit; `tests/unit/test_applied_migrations.py` fails otherwise.
- Front end (in `frontend/`): `npm run lint`, `npm run typecheck`, `npm test`, `npm run dev`.
- After changing an API schema: `uv run python -m app.export_openapi > ../frontend/openapi.json`, then `npm run gen:api`. CI fails if either is stale.
- Whole stack: `docker compose up --build` (needs `.env` from `.env.example`), page at http://localhost:5173.
- Slow or costly checks (ask first): `pytest -m real_data` (real files in `data/`, owner's machine only).

## Architecture
- `backend/app/recon`: the reconciliation engine. Pure Python, with no DB or HTTP imports. Takes parsed rows and a rule set, returns results. Tested without Postgres.
- `backend/app/exports`: builds the xlsx workbook from engine device rows. Pure, with no DB or HTTP; `app/recon` may not import openpyxl, so it lives apart.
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
- 2026-12-20 (Phase 0): Owner approved the Phase 0 dependencies (backend: fastapi, uvicorn, pydantic-settings, sqlalchemy[asyncio], asyncpg, argon2-cffi, alembic; dev: pytest, httpx, ruff, mypy, pip-audit; front end: react, vite, typescript, eslint, vitest, testing-library, jsdom, openapi-typescript, openapi-fetch) and installing uv. TypeScript pinned to 5.9 because openapi-typescript and typescript-eslint don't support 6.1+.
- 2026-12-20 (Phase 0): Owner chose to bring the identity tables and Alembic forward from Phase 3. Phase 0 has `core.app_user`, `role`, `permission`, `role_permission`, `user_role` and `user_session` (server-side sessions; only the SHA-256 of the token is stored). Login rate limiting, lockout, CSRF tokens and the audit log stay in Phase 5.
- 2026-12-20 (Phase 0): Migrations live in `backend/alembic/versions/`, which the `Edit(./migrations/**)` deny rule does not cover. The checksum test for applied migrations (planned for Phase 3) is now due as soon as one has been applied to a shared database.
- 2026-12-20 (Phase 1): Owner approved openpyxl (maintained by the openpyxl project on Heptapod/foss.heptapod.net; the standard library cannot read .xlsx) as the Excel reader. Phase 1 spec: `docs/specs/phase-1.json`. Fixtures come from an anonymiser the owner runs on `data/` (HMAC with a local secret, stratified sample of about 200 devices); fixture counts are hand-counted by Claude, real-file counts by the owner in Excel. Import profiles are frozen dataclasses until Phase 3 seeds `core.import_profile` from them.
- 2026-12-20 (Phase 1): Owner supplied the fixtures (`backend/tests/fixtures/`, made with their own anonymiser), the real header rows and the real-file counts; change 7 is resolved and the golden values with their method are in `backend/tests/fixtures/EXPECTED.md`. ΧΡΕΩΣΗ / ΜΗ_ΧΡΕΩΣΗ is the AX column `Ιδιότητα Γρ.`. The extra real columns are listed as dropped in `app/imports/profiles.py`. `pytest` excludes `real_data` by default; the owner runs `uv run pytest -m real_data`.
- 2026-12-20 (Phase 1): Owner chose to keep their own `make_fixtures.py` and `real_counts.py` (in `backend/tools/`, reference only, outside lint, mypy and CI; pandas is not a project dependency) and to delete Claude's `tools/anonymise.py`, because their scripts made the committed fixtures and counts.
- 2026-12-20 (Phase 1): Owner ran `pytest -m real_data` on the real November files: 6 passed. Parse times 5.2 s (invoice), 7.1 s (AX), 4.6 s (unit listing), about 17 s in all against the 60 s import target. Phase 1 acceptance met.
- 2026-12-20 (Phase 2): Phase 2 spec approved (`docs/specs/phase-2.json`). The owner supplied `backend/tools/monthly_recon.py` (reference only, like the other tools). Settled against it and the owner: all invoices are reconciled and tagged Greece/International (the script's Greece-only filter is not ported); a duplicated Identifier takes its first row's status; a serial charged to several customers takes its first ΧΡΕΩΣΗ line's customer; the active-units check uses ΧΡΕΩΣΗ lines active in the period, not any ΧΡΕΩΣΗ line, so the Phase 1 counts 9 / 100 are re-counted for it.
- 2026-12-20 (Phase 2): Owner confirmed the billing frequencies stay per line (Μηνιαίο 1, Τρίμηνη 3, Εξαμηνιαία 6, Ετήσια 12, Διετία 24 months). Owner decided that vehicle keys treat every Greek letter as Latin: accents removed, look-alikes as before, the others Γ→G Δ→D Θ→Q Λ→L Ξ→J Π→P Σ→S Φ→F Ψ→Y Ω→W. So Π/Ρ and Ψ/Υ give the same key. Fixture golden values recounted and unchanged.
- 2026-12-20 (Phase 3): Phase 3 spec approved (`docs/specs/phase-3.json`). Owner chose a `core.job` table polled with `SKIP LOCKED` instead of Procrastinate; all of plan section 4 migrated now (no euro columns); python-multipart approved (maintained by the FastAPI/Kludex maintainers; FastAPI needs it for multipart uploads); originals stored in `UPLOAD_DIR` under their SHA-256. Uploads accept `.xlsx` and `.csv` (stdlib `csv`; UTF-8 or Windows-1253; `,` `;` or tab); `.xls` refused. CSV rules: invoice period = upload period, checked against `End Utc` (changed from `Start Utc`, which is the service start); AX CSV needs its business line (41/49) at upload; a unit listing CSV keeps its three title rows. `imports:download` is Administrator and Billing manager only.
- 2026-12-21 (Phase 3): Owner ran `tests/api/test_real_pipeline.py` on the real November files: passed (an earlier run took 36.4 s for all three against the 60 s target). That run had found 9 invoice devices missing: key cells now refuse only Excel's own scientific notation (one digit, optional decimals, E and a sign), so IDs such as `860E1234` stay text. Phase 3 acceptance met.
- 2026-12-21 (Phase 4): Phase 4 spec approved (`docs/specs/phase-4.json`); PR #7 (Phase 3) merged. Owner chose: a run uses every confirmed (ready) file of the month plus the newest ready unit listing; exported cells use the engine's outcome names (today's sheet names and headers kept); publishing and locking are separate steps, unlock is Administrator only; `dash_history.csv` is loaded into `period_kpi` in this phase. Also approved: Device detail columns the engine lacks (`3dT active hours`, `grp`) stay as empty columns; one queued or running run per month; a locked month refuses upload, confirm, supersede, runs and publish; publishing does not change the month's status. Owner still to supply `backend/tests/fixtures/workbook_headers.json` (sheet names and header rows of `Reconciliation_2026-11_Greece.xlsx`, no data) and the header line of `dash_history.csv`.
- 2026-12-21 (Phase 4): Owner chose match % = (matched_id + matched_vehicle on the 3DT side) ÷ 3DT devices × 100. Old KPI names are ported as written in `backend/tests/fixtures/EXPECTED.md` (Phase 4): td_only_name_match is always 0, because those devices become matched_vehicle; ax_vehicles_without_serial counts lines. A user sees unpublished runs only if they hold `runs:create`.
- 2026-12-21 (Phase 4): Owner chose to time the real November run without a totals file (`real_recon_2026-11.json` not written yet): `tests/api/test_real_run.py` compares totals only when the file exists. Owner ran it on the real files: passed, run job 6.4 s against the 60 s target (whole test 38.4 s, imports included). Totals are not yet checked against the owner's own counts.
- 2026-12-21 (Phase 5): Phase 5 spec approved (`docs/specs/phase-5.json`). Owner chose: API and admin screens in this phase; password reset by an Administrator-issued one-time link, no email; TOTP for Administrators (ADR 0005 updated); `cryptography` (pyca project; stdlib has no authenticated encryption) approved to encrypt the TOTP secret.
- 2026-12-22 (Phase 5): Built in slices (`docs/specs/phase-5-slices.md`). Owner chose ("go with your suggestions"): a failed sign-in is audited with no actor and only the e-mail's SHA-256; imports, runs and exports are audited too; the app works as the NOLOGIN role `portal_app` (`DATABASE_ROLE`), which may only INSERT and SELECT audit rows. `SESSION_TTL_MINUTES` was replaced by the `session_ttl_minutes` setting. The web app uses the URL hash for navigation (no router dependency) and shows audit times in UTC. The owner's manual check is `docs/specs/phase-5-manual-check.md`.
- 2026-12-22 (Phase 6): Phase 6 spec approved (`docs/specs/phase-6.json`). Owner chose the plan's libraries (react-grid-layout, i18next and react-i18next, TanStack Virtual, Playwright and axe-core; each added at the start of its slice), no chart library (SVG), and six slices with one PR each (`docs/specs/phase-6-slices.md`). Slice 1 (dashboard API) adds no dependency; its rulings are in ADR 0006's addendum.
- 2026-12-22 (Phase 6 slice 2): i18next 27 and react-i18next 18 added (i18next project, MIT; checked: published since 2012 and 2015, about 41 and 31 million weekly downloads; one extra package, html-parse-stringify). Owner chose Greek as the default language and UTC times in the audit log; every other time is Europe/Athens.
