# 0015. Inactive devices that AX does not bill

- Status: accepted (2026-12-25: the owner decided the behaviour and approved the plan)
- Date: 2026-12-25

## Context
The owner found a device that was Unexplained with an open case, although nobody had anything to do: AX does
not bill it, and the unit listing says it is Inactive. The engine never used the unit status to decide an
outcome. The owner decided that such a device must not be Unexplained, needs no follow-up, and is left out of
that month's figures, and that a case still open for it closes by itself.

## Decision
We will give it its own outcome, `inactive_not_billed` ("Inactive, not billed").

- **When.** The device is on the 3DT invoice, is still unexplained after the rules and the vehicle match, and
  the first unit listing row for it says `Inactive`. A device whose AX line has not started yet stays
  Unexplained. Active units, units missing from the listing, and devices with any other outcome do not change.
- **Figures.** It is in no figure of the invoice's side: 3DT devices, Match % and its denominator, not matched,
  Unexplained and its variants, customer counts and gaps, products, services, connections' 3DT column, Trends.
  A customer whose only devices are such has no row. The count "All devices" still includes it, because it is
  the size of the device grid, where the device can be found.
- **Where it shows.** Devices (Outcome filter) and the device drawer; in the workbook, its Device detail row and
  one line of the Summary with how many were left out; `outcomes` in the run's totals.
- **Cases.** Publishing opens no case for it. A live case of the device is resolved as "Not billable", with an
  event in the name of the person who published; notes stay. This is the one exception to "no auto-closing"
  (2026-12-22). A case that a newer published month still needs (Unexplained there) stays open.
- **AX lines that are not charged.** A device left without a match whose serial is in AX only on ΜΗ_ΧΡΕΩΣΗ lines
  gets the review reason `ax_line_not_charged`, whatever its unit status, and the screens say so.

## Consequences
- 3DT may still charge for these devices. "3DT invoiced devices" is therefore lower than the number of devices
  on the invoice, by the number the Summary line gives. That line and the Devices filter are the only places
  where this shows.
- The golden values changed (`backend/tests/fixtures/EXPECTED.md`, "Inactive, not billed").
- Migration 0019 widens one check and changes no row. The engine version is 2.
- Published months do not change by themselves: run and publish each one again, oldest first. Until then, a
  comparison with an older month mixes the two definitions.
- `reporting.device_month` in Power BI can hold the new outcome. A report that counts `on_invoice` rows must
  leave it out to agree with `period_kpi`.

## Addendum (2026-12-25): publishing an older month again
Publishing an older month again on its own opened a second case for devices already closed by a newer month.
Now a closed case that had the device as Unexplained in that month keeps the month and stays closed, whoever
closed it, and a device that is Inactive, not billed in any newer published month gets no new case. A later
month in which the device is Unexplained still opens a new one. Second cases opened before this stay.

## Addendum (2026-12-25): the All devices figure
The owner asked that "All devices" leave these devices out too, so no dashboard figure counts them any more. This
replaces the sentence above that says it still includes them. The figure and the link behind it use one list,
`in_figures`. The Devices screen without a filter still shows every device, so it can hold more than the figure says.
