# Tools

`test_db.py` runs the database tests in parallel; see "Tests and checks" in the main README. It is in
use, unlike the scripts below. `TEST_DB_PARTS` sets the number of parts (6).

# Reference scripts (owner's machine only)

One-off scripts that read the real source files. They produced the committed November 2026
fixtures (`tests/fixtures/`) and golden counts (`tests/real_data/real_counts_2026-11.json`).
They are kept to show how those were made, not as app code: no tests, and not covered by lint,
mypy or CI. They need `openpyxl` and `pandas`; pandas is not a project dependency.

| Script | What it does |
|---|---|
| `make_fixtures.py` | Picks about 200 devices by case and writes anonymised `invoice_3dt.xlsx`, `ax.xlsx`, `unit_listing.xlsx` and `manifest.csv`. Without `--seed`, the fakes come from a random secret that is not kept. |
| `monthly_recon.py` | The pre-portal monthly reconciliation the Phase 2 engine replaces. Reads only the first AX sheet, so it is wrong on multi-sheet exports; never a source of golden values. |
| `real_counts.py` | Aggregate counts (no personal data) used as golden values; method in `tests/fixtures/EXPECTED.md`. |

Run them with `python -I` so nothing next to the data files is imported. Never run them in CI,
and review their output before anyone else reads or commits it.
