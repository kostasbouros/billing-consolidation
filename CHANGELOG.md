# Changelog

## Unreleased

### Changed

- Vehicle keys write every Greek letter as Latin and drop accents (`ΓΔΛ 12` → `GDL12`, `Ό` → `O`), so plates typed in Greek or Latin match.

### Added

- Phase 2 reconciliation engine (`app/recon`): one outcome per device for a period (matched by ID, ended line still invoiced, the four rule categories, matched by vehicle, unexplained, AX only), the unexplained split, the active-units check with `g4s_internal`, the customer roll-up with Greece/International tags, overdue-invoice flags and integrity checks. Pure Python, proven on the fixtures with hand-counted golden values; `pytest -m real_data` compares it with the owner's totals.
- `backend/tools/monthly_recon.py`: the pre-portal script the engine replaces, kept for reference.
- Phase 1 parsers (`app/imports`): the 3DT invoice, AX agreements and unit listing are detected from their headers and parsed into typed rows plus issues. Key columns stay text, every AX sheet is read and de-duplicated on (Συμφωνία, Αρ.Γρ.), and a renamed column stops the import with a clear error.
- `backend/tools/make_fixtures.py` and `real_counts.py`: the owner's one-off reference scripts that made the fixtures and the golden counts.
- Anonymised November 2026 fixtures, rule files and golden counts for the fixtures and the real files (`backend/tests/fixtures/EXPECTED.md`); `pytest -m real_data` checks the parsers against the real files on the owner's machine.
- Phase 0 skeleton: `docker compose up` runs Postgres 16, migrations and seed, the API, a stub worker and the web shell at http://localhost:5173.
- `/api/v1/health` and `/api/v1/health/ready`.
- Sign-in with an email and password (argon2id), server-side sessions in an httpOnly cookie, sign-out, `/api/v1/auth/me`, and the `require()` permission guard (401 without a session, 403 without the permission).
- First Alembic migration: users, roles, permissions and sessions in the `core` schema; `python -m app.db.seed` creates the first administrator.
- Web shell: sign-in form, sidebar, API status.
- CI: lint, types, tests, `pip-audit`, `npm audit` and a compose smoke test.
