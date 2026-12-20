# Changelog

## Unreleased

### Added

- Phase 0 skeleton: `docker compose up` runs Postgres 16, migrations and seed, the API, a stub worker and the web shell at http://localhost:5173.
- `/api/v1/health` and `/api/v1/health/ready`.
- Sign-in with an email and password (argon2id), server-side sessions in an httpOnly cookie, sign-out, `/api/v1/auth/me`, and the `require()` permission guard (401 without a session, 403 without the permission).
- First Alembic migration: users, roles, permissions and sessions in the `core` schema; `python -m app.db.seed` creates the first administrator.
- Web shell: sign-in form, sidebar, API status.
- CI: lint, types, tests, `pip-audit`, `npm audit` and a compose smoke test.
