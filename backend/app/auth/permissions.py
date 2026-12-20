"""Permission catalogue and roles (plan 6.5). Each phase adds the permissions its endpoints
use; Phase 5 completes the set. Grants are seeded, so roles can change without code."""

PERMISSIONS: dict[str, str] = {
    "users:manage": "Manage users and their roles",
    "periods:read": "See billing periods",
    "periods:create": "Open a billing period",
    "imports:read": "See imports, their issues and previews",
    "imports:create": "Upload source files",
    "imports:confirm": "Confirm or supersede an import",
    "imports:download": "Download an original uploaded file (holds personal data)",
    "profiles:read": "See import profiles",
    "jobs:read": "See background job status",
}

ADMINISTRATOR = "administrator"
_READ = frozenset({"periods:read", "imports:read", "profiles:read", "jobs:read"})
ROLES: dict[str, tuple[str, frozenset[str]]] = {
    ADMINISTRATOR: ("Administrator", frozenset(PERMISSIONS)),
    "billing_manager": (
        "Billing manager",
        _READ | {"periods:create", "imports:create", "imports:confirm", "imports:download"},
    ),
    "analyst": ("Analyst", _READ | {"imports:create"}),
    "viewer": ("Viewer", frozenset({"periods:read"})),
    "auditor": ("Auditor", _READ),
}
