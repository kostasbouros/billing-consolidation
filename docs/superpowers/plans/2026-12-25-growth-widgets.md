# Growth widgets: plan

**Spec:** `docs/decisions/0014-growth-and-splits-on-the-fly.md`. Built in one session, tests first, two steps.
No migration, no new package.

## Step 1: growth, years, connections
| Part | Where | Tested by |
|---|---|---|
| Which months and years are shown and compared | new `app/dashboards/periods.py`: `columns(last, loaded, months, years, change) -> list[Column]` | `tests/unit/test_periods.py` |
| Settings `years` (2, 3, 5), `change` (`previous`, `year_before`), sort by change; measures `connections`, `subscriptions` | `measures.py`, `catalogue.py` | `tests/unit/test_measures.py` |
| Counting: every month once, then the columns | `app/db/measures.py`, `app/db/connections.py` | `tests/api/test_growth_api.py`, hand values in `EXPECTED.md` |
| The AI's choices and instructions | `proposals.py`, `ai_providers.py` | `tests/unit/test_proposals.py`, with the owner's own request |
| Settings panel, table, names, texts | `frontend/src/dashboards` | Vitest, `e2e/builder.spec.ts` |

## Step 2: splits on the fly
| Part | Where | Tested by |
|---|---|---|
| The list of columns that may be a split | new `app/dashboards/fields.py`; a test fails when a column is neither listed nor excluded | unit |
| Counting and filtering by them | `app/db/measures.py`, `app/db/results.py` | the generated test: each figure equals the list it opens |
| Settings panel, Devices screen, AI choices | as step 1 | as step 1 |

## Must also hold
- A month without data is "—", not 0; a rise from 0 has a value and no %.
- A value that only the earlier month has keeps its row, so a loss is not hidden.
- Saved widgets keep working unchanged.
- A connection with lines on two products is in both rows and once in the total.
- Speed on twelve full-size months: 1 s, and 2 s with a split. Connections and subscriptions: 1.1 s
  and 2.2 s, accepted by the owner on 2026-12-25 after they measured 1.04 s and 2.11 s.
