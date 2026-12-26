"""Permission catalogue and roles (plan 6.5). Each phase adds the permissions its endpoints
use; Phase 5 completes the set. Grants are seeded, so roles can change without code."""

PERMISSIONS: dict[str, str] = {
    "users:manage": "Manage users and their roles",
    "periods:read": "See billing periods",
    "periods:create": "Open a billing period",
    "imports:read": "See imports, their issues and previews",
    "imports:create": "Upload source files",
    "imports:confirm": "Confirm or supersede an import",
    "imports:delete": "Remove an import, with the runs that used it",
    "imports:download": "Download an original uploaded file (holds personal data)",
    "distributors:edit": "Add, rename and remove 3DTracking distributors",
    "profiles:read": "See import profiles",
    "jobs:read": "See background job status",
    "runs:read": "See reconciliation runs and their results (Viewer and Auditor: published only)",
    "runs:create": "Start a reconciliation run",
    "runs:publish": "Publish a run as the month's official one",
    "periods:delete": "Delete a month with its files, runs and figures",
    "periods:lock": "Lock a month that has a published run",
    "periods:unlock": "Reopen a locked month",
    "exports:create": "Export a run's results as xlsx or csv",
    "lists:export": "Download the list behind a team KPI as xlsx",
    "roles:read": "See roles and the permission catalogue",
    "settings:read": "See thresholds and settings",
    "settings:edit": "Change thresholds and settings",
    "texts:edit": "Translate and correct the texts on the screens",
    "audit:read": "Read the audit log",
    "dashboards:read": "See dashboards shared with you and the default dashboard",
    "dashboards:create": "Create, save and copy your own dashboards",
    "dashboards:share": "Share your own dashboards with users or roles",
    "dashboards:edit_default": "Change the system default dashboard",
    "cases:read": "See review cases, their notes and history",
    "cases:work": "Open, assign, note and resolve review cases",
    "rules:read": "See the classification rules and their versions",
    "rules:edit": "Preview and save a new version of the classification rules",
    "mappings:read": "See the customer mapping queue and confirmed mappings",
    "mappings:edit": "Confirm or clear customer mappings",
}

ADMINISTRATOR = "administrator"
_READ = frozenset({"periods:read", "imports:read", "profiles:read", "jobs:read", "runs:read"})
_OWN_DASHBOARDS = frozenset({"dashboards:read", "dashboards:create", "dashboards:share"})
_REVIEW_READ = frozenset({"cases:read", "rules:read", "mappings:read"})
# Plan 6.5: the Analyst works cases and edits mappings, but not rules.
_REVIEW_WORK = _REVIEW_READ | {"cases:work", "mappings:edit"}
_VIEWER = frozenset({"periods:read", "runs:read"}) | _OWN_DASHBOARDS
ROLES: dict[str, tuple[str, frozenset[str]]] = {
    ADMINISTRATOR: ("Administrator", frozenset(PERMISSIONS)),
    "billing_manager": (
        "Billing manager",
        _READ
        | {
            "periods:create",
            "imports:create",
            "imports:confirm",
            "imports:delete",
            "imports:download",
            "distributors:edit",
            "runs:create",
            "runs:publish",
            "periods:delete",
            "periods:lock",
            "exports:create",
            "lists:export",
            "roles:read",
            "settings:read",
            "rules:edit",
        }
        | _OWN_DASHBOARDS
        | _REVIEW_WORK,
    ),
    "analyst": (
        "Analyst",
        _READ
        | {"imports:create", "runs:create", "exports:create", "lists:export"}
        | _OWN_DASHBOARDS
        | _REVIEW_WORK,
    ),
    "viewer": ("Viewer", _VIEWER),
    # Sales, support, implementation and management: a Viewer who may take the KPI lists away.
    "operations": ("Operations", _VIEWER | {"lists:export"}),
    "auditor": ("Auditor", _READ | {"roles:read", "audit:read", "dashboards:read"} | _REVIEW_READ),
}
