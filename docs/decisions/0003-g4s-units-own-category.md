# 0003. G4S units get their own category in the active-units check

- Status: accepted
- Date: 2026-12-20

## Context
The company `G4S` is disregarded on the invoice side, and as a result 101 Active units were silently left out of the active-units check last month.

## Decision
We will keep disregarding `G4S` and `G4S DEMO COMPANY` when building the 3DT side of the reconciliation. In the active-units check, units of these companies are reported under their own category, `g4s_internal`, instead of being dropped.

## Consequences
- Internal units become visible and can be reviewed without affecting customer figures.
- The list of disregarded companies remains a rule in the database (`rule` category `disregard`) and is not hard-coded.
