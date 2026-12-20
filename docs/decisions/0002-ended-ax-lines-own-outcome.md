# 0002. Ended AX lines get their own outcome

- Status: accepted
- Date: 2026-12-20

## Context
1,103 ΧΡΕΩΣΗ lines in the November AX export have a service end date before the period. The current script counts them as billing the device, which can hide devices we pay 3DTracking for but no longer bill.

## Decision
We will count an AX line as billing a device only if it is active in the period: service start is blank or on or before the period end, and service end is `1900-01-01` (no end) or on or after the period start. A device on the 3DT invoice whose only ΧΡΕΩΣΗ lines ended before the period gets the outcome `ended_line_still_invoiced`. It is reported on its own and included in the integrity sum.

## Consequences
- The matched count drops compared with the old script. Expect this when comparing November with earlier months.
- Billing staff get a list to chase: devices that are still invoiced to us although their AX service has ended.
- The active-in-period rule is defined in one place (plan section 2) and is tested.
