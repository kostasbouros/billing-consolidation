# 0014. Growth, years and splits made on the fly

- Status: accepted (2026-12-25: the owner asked for it and approved the design)
- Date: 2026-12-25

## Context
The owner asked the AI for "the per year, month and product growth or loss in percentage and values" and
got "Not possible". The data was there; the list of choices (ADR 0012) had no calculation, no year and no
connections. The owner asked that what a request needs is made on the fly wherever the data supports it.

## Decision
**Growth.** A measure over time can show, for each month, the change in value and in % against the month
before or the same month a year before. The server calculates it. With no month to compare with, or an
earlier figure of zero, there is no percentage: the page shows "—", never 0%. Match % changes in points.

**Years.** A widget can also show the last years. A year is its last loaded month, never a sum, because
the same device or connection is in every month. It is compared with the last loaded month of the year
before, and the widget names both months.

**Connections and subscriptions** become approved measures, with the owner's definitions of ADR 0006. A
month needs its confirmed agreements file only, not a run. A request for "growth" that does not say of
what means connections, and the widget says so.

**Splits on the fly.** Any column of the loaded files can be a split or a filter, and so can the year,
quarter or month of a date column, without a new approval of each. This replaces the rule of ADR 0012
that the owner approves each breakdown. Columns that identify a person, a vehicle or a device (names of
people, unit names, IMEI, serial, SIM, plate, job number, agreement number) are never offered, and neither
are the codes of one customer's contract, project or document. Each column that is left out is listed in
`app/dashboards/fields.py` with the reason, and a test fails if a new column is in neither list. **What is
counted** still needs the owner's approval and a number worked out by hand.

**A device's value** comes from its own rows in the files of its month's run: its row in the newest unit
listing, every AX line with its serial, charged or not, and its invoice lines. A device matched by vehicle
has no AX line with its own serial, so it has no value for an AX column. A device can have several AX lines,
so the parts can add up to more than the total, and there is no "Other" row for them.

**The AI still only chooses settings** (ADR 0013). It writes no formula and no SQL: a wrong formula would
look exactly like a right number, and could not be checked against the rows behind it.

**Not possible:** euro amounts (ADR 0001) and forecasts.

## Considered and rejected
- Formulas written by the AI or by users, for the reason above.
- Rebuilding earlier years from the start and end dates of today's agreement lines. Tested on the real
  files: of 404 connections that left the file between October and November 2026, 6 had reached their end
  date. Lines are removed, not ended, so past losses would be missing and growth would look too high.

## Consequences
- Yearly growth needs a file from the year before. The agreements file of one month is enough.
- Months older than the retention setting are deleted, so a comparison over more years needs a longer one.
- Device growth also moves when a month was run without all its invoices. The widget cannot tell.
