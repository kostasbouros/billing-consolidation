# Billing Consolidation Portal

Reconciles the 3DTracking invoice, the AX agreements and the unit listing for G4S Mobility.
The plan is [docs/implementation_plan_v2.1.md](docs/implementation_plan_v2.1.md); decisions are in [docs/decisions/](docs/decisions/).

Status: Phase 3 (schema and import pipeline). Files can be uploaded, checked, previewed and confirmed
through the API; there are no screens for it yet.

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

## Import files (API)

Open the month, upload the three files (`.xlsx` or `.csv`; one request may carry several), let the
worker import them, then look at the preview and confirm. Uploads are kept in the `uploads` volume
(`UPLOAD_DIR`) under their SHA-256; the same file twice is refused with a link to the first batch.

```sh
API=http://localhost:5173/api/v1
curl -c jar -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"..."}' $API/auth/login
curl -b jar -H 'Content-Type: application/json' -d '{"period":"2026-11"}' $API/periods
curl -b jar -F period=2026-11 -F files=@invoice.xlsx -F files=@ax.xlsx -F files=@units.xlsx \
     -H 'Idempotency-Key: nov-1' $API/imports          # 202, one batch and job per file
curl -b jar $API/imports/1                              # status: uploaded, validating, needs_review or failed
curl -b jar $API/imports/1/issues                       # what the checks found, by sheet, row and column
curl -b jar $API/imports/1/preview                      # counts and the diff against last month
curl -b jar -X POST $API/imports/1/confirm              # needs_review -> ready
```

A CSV needs a little more at upload: an AX CSV its business line (`-F ax_entity=41` or `49`);
an invoice CSV takes its month from `period`, and most of its `End Utc` dates must fall in it.
A newer file for the same month replaces a confirmed one with
`POST /imports/{old}/supersede` and the body `{"by": <new id>}`.

## Develop locally

Needs [uv](https://docs.astral.sh/uv/) and Node 26. VS Code users can instead "Reopen in Container" (`.devcontainer/`).

```sh
docker compose up -d --wait postgres

cd backend
uv sync
uv run alembic upgrade head
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a-long-password' uv run python -m app.db.seed
uv run uvicorn app.asgi:app --reload           # API on :8000
uv run python -m app.worker                    # import jobs (another terminal)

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

The committed fixtures and golden counts were made on the owner's machine with two one-off reference
scripts in `backend/tools/` (see its README). They need pandas, which is not a project dependency:

```bash
python -I backend/tools/make_fixtures.py "<invoice.xlsx>" "<ax.xlsx>" "<unit_listing.xlsx>" backend/tests/fixtures --seed 1
python -I backend/tools/real_counts.py "<invoice.xlsx>" "<ax.xlsx>" "<unit_listing.xlsx>" counts.json
```

Commit the generated fixtures; don't regenerate them in CI. The real-file tests run only on the owner's
machine: `uv run pytest -q -s -m real_data` (backend). With Postgres running, that includes
`tests/api/test_real_pipeline.py`, which loads the November files through the import pipeline and prints
the time for each against the 60 s target.

The parsers read a file and say which source it is:

```python
from pathlib import Path
from app.imports.parse import parse_file

result = parse_file(Path("tests/fixtures/ax.xlsx"))   # InvoiceFile, AxFile or UnitListing
print(len(result.lines), [i.code for i in result.issues])
```
