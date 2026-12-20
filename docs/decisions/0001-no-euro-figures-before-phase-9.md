# 0001. No euro figures before Phase 9

- Status: accepted
- Date: 2026-12-20

## Context
Plan v2 stored 3DTracking cost and AX price on every line so the dashboard could put a euro value on the gap, visible only to roles with `finance:view`. That adds a per-field permission to every endpoint, export, widget and audit record, and more personal and commercial data to protect. The owner's first goal is counts the team can trust, replacing the Excel workflow.

## Decision
We will not import or show cost and price columns in phases 0 to 8. `Service Cost`, `Cost`, `Total Cost`, `Τιμή`, `Έκπτωση Fix` and `Σύνολο` are dropped at import. Euro figures, `finance:view` and gap valuation are added in Phase 9 with a migration and a test that no euro field reaches a user without the permission.

## Consequences
- The MVP is simpler, and no money data can leak through it.
- The dashboard shows counts only. Ranking customers by money waits for Phase 9.
- Phase 9 must import the cost and price columns from new uploads. Earlier periods have no euro data unless their files are imported again.
