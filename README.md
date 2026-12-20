# Billing Consolidation Portal

Reconciles the 3DTracking invoice, the AX agreements and the unit listing for G4S Mobility.
The plan is [docs/implementation_plan_v2.1.md](docs/implementation_plan_v2.1.md); decisions are in [docs/decisions/](docs/decisions/).

Status: Phase 0 (skeleton). Sign-in, health checks and an empty shell; no reconciliation yet.

## Run everything with Docker

Needs Docker Desktop.

```sh
cp .env.example .env        # then set POSTGRES_PASSWORD, ADMIN_EMAIL and ADMIN_PASSWORD (12+ chars)
docker compose up --build
```

Open <http://localhost:5173> and sign in with `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
The `migrate` service applies migrations and creates that administrator on the first run only.
Changing `ADMIN_PASSWORD` later does not reset it.

Check the API:

```sh
curl http://localhost:5173/api/v1/health/ready   # {"status":"ready","database":"ok"}
curl -i http://localhost:5173/api/v1/auth/me     # 401 without a session
```

API docs: <http://localhost:8000/api/docs>. Stop with `docker compose down` (add `-v` to delete the local database).

## Develop locally

Needs [uv](https://docs.astral.sh/uv/) and Node 26. VS Code users can instead "Reopen in Container" (`.devcontainer/`).

```sh
docker compose up -d --wait postgres

cd backend
uv sync
uv run alembic upgrade head
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a-long-password' uv run python -m app.db.seed
uv run uvicorn app.asgi:app --reload           # API on :8000

cd ../frontend
npm ci
npm run dev                                    # shell on :5173, /api proxied to :8000
```

## Tests and checks

| What | Command (directory) |
|---|---|
| Fast tests, no database | `uv run pytest -q tests/unit` (backend) |
| Database tests (Postgres running) | `uv run pytest -q tests/api` (backend) |
| Lint and types | `uv run ruff check app tests alembic` and `uv run mypy` (backend) |
| Front end | `npm run lint`, `npm run typecheck`, `npm test` (frontend) |
| Regenerate the API client after a schema change | `uv run python -m app.export_openapi > ../frontend/openapi.json` (backend), then `npm run gen:api` (frontend) |

CI (`.github/workflows/ci.yml`) runs all of these, plus `pip-audit`, `npm audit` and a `docker compose up` smoke test.

## Data

Real source files hold personal data. They stay in `data/` on the owner's machine and are never committed.
Tests use anonymised fixtures only.
