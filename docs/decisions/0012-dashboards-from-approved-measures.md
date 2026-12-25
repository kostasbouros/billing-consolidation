# 0012. Dashboards from approved measures instead of a fixed widget catalogue

- Status: accepted (2026-12-24: the owner accepted it as written); partly superseded by
  [ADR 0014](0014-growth-and-splits-on-the-fly.md) (2026-12-25: a breakdown by a column of the loaded files
  no longer needs its own approval)
- Date: 2026-12-24

## Context
ADR 0006 offers a fixed catalogue of widget types. Each type fixes what is counted, how it is split,
how it is drawn and where it links, so every new combination needs a release. The owner wants users
to combine approved numbers, breakdowns, filters and charts freely, without writing formulas, and
every number must still agree with the records behind it.

## Decision
**The registry.** We will keep one list of approved measures in code
(`app/dashboards/measures.py`). Each entry says which rows it counts, which grid list shows them, and
which breakdowns, filters and charts it allows. One general widget type, `measure`, reads from it. The
ten existing widget types stay, and no saved dashboard is converted automatically.

**Who approves.** The owner approves each new measure and each new breakdown of one. It comes with an
expected number worked out by hand, a name and definition in Greek and English, and a changelog line.
A new combination of approved parts needs no release.

**The first measures.** Dimensions are the eight of ADR 0006.

| Measures | Counts | Breakdowns | Filters |
|---|---|---|---|
| `devices`, `td_devices`, `matched`, `probable_swaps` | devices | all eight | all eight |
| `unexplained`, `ended_line_still_invoiced`, `ax_only`, `new_unexplained`, `stuck_unexplained`, `silent_unexplained` | devices | all but outcome, which the measure fixes | all but outcome |
| `match_pct` | matched ÷ 3DT devices × 100 | none | all eight |
| `customers_gap`, `overdue_lines`, `active_not_billed`, `open_cases` | customers, AX lines, units, cases | none | none |

- **Matched** means matched by ID or by vehicle, counted on the 3DT invoice side (approved by the
  owner on 2026-12-24).
- **Gap** (unexplained minus AX only) is split by customer only. The subtraction would work for a
  product or a region, but what it means for the business there is not agreed. Each customer's gap
  will link to both its parts: the unexplained devices and the AX-only devices.
- **Connections and subscriptions** keep today's breakdowns: by product, and by month for B2B or B2C.
  Any other needs the owner's definition first.
- Gap and connections stay in their existing widgets for now; they are not in the first registry.

**Agreement with the grid.** One server function turns a measure, its filters and the part clicked into
a selection of rows. The widget counts with it and the grid lists with it.

**Totals and parts.**
- The server counts the total separately; the page never adds up the parts. A device can have several
  services or business lines, so those parts can exceed the total, and no chart shows them as shares
  of a whole.
- Devices with no value get their own row, "(blank)", which opens them.
- When a list is cut short, an "Other" row holds the rest. It is not a link, because the grid cannot
  list "all but these". Service and business line get no "Other" row, only the number of values left out.

**Filters only narrow.** A dashboard's filter is added to a widget's own filters and never replaces
them, so two that conflict give an empty result, and the widget says why. A widget may keep its own
value or ignore a dashboard filter, and it always names a filter that is not applied to it.

**Retired measures.** A retired measure shows a placeholder and, where there is one, a replacement. A
dashboard that already holds one can still be saved. Its key is never used again for something else.

**Kept from ADR 0006:** no formulas written by users, a widget's number equals the grid's, data is
always read with the viewer's rights, and the rules on ownership, copies and sharing. This record
replaces only the "fixed catalogue" part, and 0006 is marked as partly superseded.

## Consequences
- Users build new views without a release. A new measure is still a reviewed change.
- One test generated from the registry can check every allowed measure and breakdown against the grid.
- A valid widget can still answer a different question from the one the user meant, so each widget must
  say how it is counted.
- Free combinations can be slow. The speed must be measured on full-size months before the first release.
- The old widget types and the new one exist side by side until conversion is offered, which is a
  separate decision.
- An older version of the portal shows the new widget as no longer available, so the type stays behind a
  server switch until its speed is proven.
- No migration and no new package. Euro figures stay out (ADR 0001).

## Addendum (2026-12-24, months)
- The owner approved showing a measure month by month, alone or with one breakdown: the last 3, 6, 12
  or 24 months up to the month on screen. It is a setting of the `measure` widget (`months`), not a
  ninth dimension, so it is neither a filter nor a value of the device grid.
- The ten device measures take months with or without a breakdown, and `match_pct` without one.
  `customers_gap`, `overdue_lines`, `active_not_billed` and `open_cases` do not: they need their own
  approval.
- The month on screen uses the run on screen; every other month its published run. Months before the
  first published one are left out. A month between without one has no figure, which is not zero.
- Each month is counted from its own run by the code that counts one month, so it equals that month's
  widget and the list its link opens. There is no total of the months: a device is in several.
- With a breakdown, the newest month chooses and orders the rows; values that only older months have
  follow them. A customer whose key changed between months has two rows.
- "Unexplained for 2+ months" now makes Postgres hash the earlier month's devices, because without
  statistics on a new run's rows it compared every pair (up to 37 s for twelve months).
