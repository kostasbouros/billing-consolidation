"""Permission catalogue. Phase 0 has one; Phase 5 adds the full set from plan 6.5."""

PERMISSIONS: dict[str, str] = {
    "users:manage": "Manage users and their roles",
}

ADMINISTRATOR = "administrator"
# Administrator holds every permission in the catalogue.
ROLES: dict[str, tuple[str, frozenset[str]]] = {
    ADMINISTRATOR: ("Administrator", frozenset(PERMISSIONS)),
}
