# 0018. A distributor's region, tested by rules

- Status: accepted (2026-12-26: the owner approved the plan)
- Date: 2026-12-26

## Context
A device of another region that is on the 3DT invoice but not in AX was Unexplained and opened a review case,
even when its region explained it. The only region was the Greece/International tag, guessed per invoice, which
no rule could test. No source file has a region column. The owner asked that the region decide the outcome, and
chose that a region follows the distributor (ADR 0017) and that the outcome is a category users name (ADR 0016).
The design is `docs/superpowers/specs/2026-12-26-distributor-region-design.md`.

## Decision
We will keep a region on each distributor and let rules test it.

- **The region** is optional text, at most 100 characters, kept with the distributor by whoever may edit it
  (`distributors:edit`). A distributor that is brought back keeps its region.
- **A device** has the region of its distributor. Without a distributor, or with one that has no region, it has
  none, and a condition on the region does not match. Nothing is guessed.
- **Rules** have the field `distributor_region`. Like the other fields it ignores capitals, accents and extra spaces.
- **Only 3DT devices without a match** (`td_only`) is a third choice for what a rule of an own category applies
  to. It reaches Unexplained devices only, so a device that AX bills and 3DTracking does not still shows as AX only.
- **Two passes.** A device's distributor is worked out from a result but depends on no outcome. When a rule tests
  the region and a device has one, the run reconciles, works out the distributors, and reconciles again with
  their regions. The preview does the same, so it shows what the run will give.
- **The Greece/International tag** stays as it is. The screens call it "Invoice region"; its name in the API, the
  files and Power BI does not change.
- **Privacy.** A region is free text, so the audit log records that it changed, not what it says.

## Consequences
- 3DT devices, Matched and Match % do not change. Golden values stay the same. The engine version is 4.
- A changed region counts from the next run. Months already published must be run and published again, oldest
  first. A case already open stays until a person closes it.
- A run does not store the region it used. After a region changes, an older run still shows its outcome, but not
  the region behind it.
- Migration 0025 widens a check and cannot be undone while a rule uses `td_only`. The version before it would
  apply such a rule to every device. Migration 0026 adds a column that may be empty.
- A region is not a breakdown, filter or column in reports. Category and Distributor are; a new breakdown needs
  the owner's approval (ADR 0012).
