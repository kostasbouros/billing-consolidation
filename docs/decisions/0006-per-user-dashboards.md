# 0006. Per-user dashboards from a fixed widget catalogue

- Status: accepted
- Date: 2026-12-20

## Context
The owner wants each user to set up their own dashboards, share them, and copy dashboards others have shared. Letting users write free queries or formulas would allow numbers that disagree with the reconciliation, and could reach data a user isn't allowed to see.

## Decision
We will offer a fixed catalogue of widget types, each with a versioned config schema. Filters are limited to these dimensions: customer, company, product, service, region, business line, unit status and outcome. Widget data comes from the same queries as the device and customer grids, and is always computed with the viewer's permissions.

Dashboards are owned by a user and can be shared read-only with named users or roles; anyone who can see one can copy it. The plan's section 7.2 layout is the system default: a user's first edit saves their own copy, and "Reset" returns to the default. This is built in Phase 6.

## Consequences
- A widget's number always equals the matching filtered grid, and sharing never widens access.
- Users can't build their own measures; new widget types need a release.
- Stored layouts need a data migration when a widget schema changes. A retired widget type shows a placeholder instead of breaking the page.
- One new front-end dependency (react-grid-layout), to be approved in Phase 6.

## Addendum (2026-12-22, Phase 6 slice 1)
- Permissions: `dashboards:read` (every role), `dashboards:create` and `dashboards:share` (Administrator, Billing manager, Analyst, Viewer), `dashboards:edit_default` (Administrator). The Auditor reads only.
- A user's save of the system default creates their personal copy (`is_default_copy`, at most one per user), shown in place of the default; "Reset" deletes it. Saving onto the default again while a copy exists answers 409. The default and personal copies can't be shared; copy them first.
- Widget data answers `retired` for a type or version the catalogue no longer has, and `invalid` for a config that doesn't validate, without failing the other widgets.
- A dashboard shared by a user who is later deactivated stays visible, read-only, to its grantees.
