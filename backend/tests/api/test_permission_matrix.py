"""Permission matrix (phase-5 spec): every route x every role.

The table is written by hand from plan 6.5 (roles) and the phase specs, not generated from the
code. A role in a route's set must get past the permission check (any answer but 401 or 403:
the placeholder ids do not exist, so 404 or 422 is the usual answer and nothing changes); a role
outside it must get 403. A route missing from the table fails the test. Without a session every
route but health and login answers 401: tests/unit/test_route_permissions.py.
"""

import re

import pytest

from tests.api.portal import ROLES, Portal

A, B, N, V, U = "administrator", "billing_manager", "analyst", "viewer", "auditor"
O = "operations"  # noqa: E741 - a Viewer who may download the lists behind the team KPIs
EVERYONE = frozenset({A, B, N, V, O, U})
READ_IMPORTS = frozenset({A, B, N, U})  # the Viewer reads published runs only
PIPELINE = frozenset({A, B, N})  # upload, run, export: not the Viewer, Operations or the Auditor
LISTS = frozenset({A, B, N, O})  # the xlsx of one team KPI's list
MANAGERS = frozenset({A, B})  # confirm, publish, lock (plan 6.5: no publish for the Analyst)
ADMIN = frozenset({A})
OWNERS = frozenset({A, B, N, V, O})  # own, copy and share dashboards (plan 6.5: not the Auditor)
REVIEW_READ = frozenset({A, B, N, U})  # cases, rules and mappings: not the Viewer
CASE_WORKERS = frozenset({A, B, N})  # plan 6.5: billing managers and analysts work cases

TABLE: dict[tuple[str, str], frozenset[str]] = {
    # Public, or open to anyone signed in.
    ("GET", "/api/v1/health"): EVERYONE,
    ("GET", "/api/v1/health/ready"): EVERYONE,
    ("POST", "/api/v1/auth/login"): EVERYONE,
    ("POST", "/api/v1/auth/password/reset"): EVERYONE,
    ("GET", "/api/v1/auth/me"): EVERYONE,
    ("POST", "/api/v1/auth/refresh"): EVERYONE,
    ("POST", "/api/v1/auth/password"): EVERYONE,
    ("POST", "/api/v1/auth/logout"): EVERYONE,
    # Two-factor sign-in is for administrators only.
    ("POST", "/api/v1/auth/totp/enroll"): ADMIN,
    ("POST", "/api/v1/auth/totp/confirm"): ADMIN,
    ("POST", "/api/v1/auth/totp/verify"): ADMIN,
    # Periods: everyone reads; billing managers open and lock; only an administrator unlocks.
    ("GET", "/api/v1/periods"): EVERYONE,
    ("POST", "/api/v1/periods"): MANAGERS,
    ("POST", "/api/v1/periods/{period}/lock"): MANAGERS,
    ("POST", "/api/v1/periods/{period}/unlock"): ADMIN,
    ("GET", "/api/v1/periods/{period}/removal"): MANAGERS,
    ("DELETE", "/api/v1/periods/{period}"): MANAGERS,
    # The AI summary: everyone reads it; who may start a run may ask for one (it costs money).
    ("GET", "/api/v1/periods/{period}/summary"): EVERYONE,
    ("POST", "/api/v1/periods/{period}/summary"): PIPELINE,
    # Imports.
    ("POST", "/api/v1/imports"): PIPELINE,
    ("GET", "/api/v1/imports"): READ_IMPORTS,
    ("GET", "/api/v1/imports/{batch_id}"): READ_IMPORTS,
    ("GET", "/api/v1/imports/{batch_id}/issues"): READ_IMPORTS,
    ("GET", "/api/v1/imports/{batch_id}/preview"): READ_IMPORTS,
    ("GET", "/api/v1/imports/{batch_id}/download"): MANAGERS,  # the original holds personal data
    ("POST", "/api/v1/imports/{batch_id}/confirm"): MANAGERS,
    ("POST", "/api/v1/imports/{batch_id}/supersede"): MANAGERS,
    ("GET", "/api/v1/imports/{batch_id}/columns"): PIPELINE,
    ("POST", "/api/v1/imports/{batch_id}/columns"): PIPELINE,
    ("GET", "/api/v1/imports/{batch_id}/removal"): MANAGERS,
    ("DELETE", "/api/v1/imports/{batch_id}"): MANAGERS,
    # Distributors: whoever uploads a file may say whose it is; the list is the managers'.
    ("PUT", "/api/v1/imports/{batch_id}/distributor"): PIPELINE,
    ("GET", "/api/v1/distributors"): EVERYONE,
    ("POST", "/api/v1/distributors"): MANAGERS,
    ("PATCH", "/api/v1/distributors/{distributor_id}"): MANAGERS,
    ("DELETE", "/api/v1/distributors/{distributor_id}"): MANAGERS,
    ("GET", "/api/v1/import-profiles/{source_type}"): READ_IMPORTS,
    ("GET", "/api/v1/jobs/{job_id}"): READ_IMPORTS,
    # Runs and results: everyone with runs:read; the Viewer and Auditor see published runs only.
    ("POST", "/api/v1/runs"): PIPELINE,
    ("GET", "/api/v1/runs"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}"): EVERYONE,
    ("POST", "/api/v1/runs/{run_id}/publish"): MANAGERS,
    ("GET", "/api/v1/runs/{run_id}/kpis"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/devices"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/ended-lines"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/customers"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/products"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/services"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/unexplained"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/active-findings"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/overdue"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/compare/{other_id}"): EVERYONE,
    ("GET", "/api/v1/runs/{run_id}/compare/{other_id}/devices"): EVERYONE,
    ("GET", "/api/v1/devices/{key}/history"): EVERYONE,
    ("GET", "/api/v1/trends"): EVERYONE,
    # Exports: made by those who run; read by anyone who may read the run.
    ("POST", "/api/v1/runs/{run_id}/exports"): PIPELINE,
    ("POST", "/api/v1/runs/{run_id}/list-exports"): LISTS,
    ("GET", "/api/v1/exports/{export_id}"): EVERYONE,
    ("GET", "/api/v1/exports/{export_id}/download"): EVERYONE,
    # Administration.
    ("GET", "/api/v1/users"): ADMIN,
    ("POST", "/api/v1/users"): ADMIN,
    ("GET", "/api/v1/users/{user_id}"): ADMIN,
    ("PATCH", "/api/v1/users/{user_id}"): ADMIN,
    ("DELETE", "/api/v1/users/{user_id}"): ADMIN,
    ("POST", "/api/v1/users/{user_id}/roles"): ADMIN,
    ("DELETE", "/api/v1/users/{user_id}/roles/{role}"): ADMIN,
    ("POST", "/api/v1/users/{user_id}/reset-link"): ADMIN,
    ("GET", "/api/v1/audit-log"): frozenset({A, U}),
    ("GET", "/api/v1/roles"): frozenset({A, B, U}),
    ("GET", "/api/v1/permissions"): frozenset({A, B, U}),
    ("GET", "/api/v1/settings"): MANAGERS,
    ("GET", "/api/v1/settings/{key}"): MANAGERS,
    ("PATCH", "/api/v1/settings/{key}"): ADMIN,
    # Screen translations: the texts are public, because the sign-in page shows them.
    ("GET", "/api/v1/ui-texts"): EVERYONE,
    ("GET", "/api/v1/ui-languages"): ADMIN,
    ("GET", "/api/v1/ui-languages/{lang}"): ADMIN,
    ("PATCH", "/api/v1/ui-languages/{lang}"): ADMIN,
    ("POST", "/api/v1/ui-languages/{lang}/translate"): ADMIN,
    ("PUT", "/api/v1/ui-languages/{lang}/texts"): ADMIN,
    # Dashboards (phase-6 spec): everyone reads; the Auditor cannot own, copy or share.
    ("GET", "/api/v1/dashboard-widgets"): EVERYONE,
    ("GET", "/api/v1/dashboard-measures"): EVERYONE,
    # Asking the AI for widgets: everyone who may build a dashboard (owner's decision, ADR 0013).
    ("POST", "/api/v1/dashboard-proposals"): OWNERS,
    ("GET", "/api/v1/dashboard-proposals/{proposal_id}"): OWNERS,
    ("GET", "/api/v1/dashboards"): EVERYONE,
    ("POST", "/api/v1/dashboards"): OWNERS,
    # Ownership and sharing are checked in code: a dashboard the user can't see answers 404.
    ("GET", "/api/v1/dashboards/grantees"): OWNERS,
    ("GET", "/api/v1/dashboards/{dashboard_id}"): EVERYONE,
    ("PATCH", "/api/v1/dashboards/{dashboard_id}"): EVERYONE,
    ("DELETE", "/api/v1/dashboards/{dashboard_id}"): EVERYONE,
    ("POST", "/api/v1/dashboards/{dashboard_id}/copy"): OWNERS,
    ("POST", "/api/v1/dashboards/{dashboard_id}/reset"): EVERYONE,
    ("GET", "/api/v1/dashboards/{dashboard_id}/shares"): OWNERS,
    ("POST", "/api/v1/dashboards/{dashboard_id}/shares"): OWNERS,
    ("DELETE", "/api/v1/dashboards/{dashboard_id}/shares/{share_id}"): OWNERS,
    # Widget data reads the run with the viewer's own rights (runs:read).
    ("POST", "/api/v1/runs/{run_id}/widget-data"): EVERYONE,
    ("POST", "/api/v1/runs/{run_id}/filter-values"): EVERYONE,
    # Review cases (phase-7 spec).
    ("GET", "/api/v1/cases"): REVIEW_READ,
    ("POST", "/api/v1/cases"): CASE_WORKERS,
    ("GET", "/api/v1/cases/{case_id}"): REVIEW_READ,
    ("PATCH", "/api/v1/cases/{case_id}"): CASE_WORKERS,
    ("POST", "/api/v1/cases/{case_id}/notes"): CASE_WORKERS,
    ("POST", "/api/v1/cases/bulk"): CASE_WORKERS,
    # Marks set by hand on many devices.
    ("GET", "/api/v1/device-marks/products"): CASE_WORKERS,
    ("POST", "/api/v1/device-marks"): CASE_WORKERS,
    ("POST", "/api/v1/device-marks/{batch_id}/undo"): CASE_WORKERS,
    # Rules: plan 6.5, the Analyst reads but does not edit them.
    ("GET", "/api/v1/rules"): REVIEW_READ,
    # Category names, for everyone who sees a run's devices.
    ("GET", "/api/v1/rule-categories"): EVERYONE,
    ("GET", "/api/v1/rules/versions"): REVIEW_READ,
    ("POST", "/api/v1/rules/preview"): MANAGERS,
    ("POST", "/api/v1/rules"): MANAGERS,
    # Mappings: plan 6.5, the Analyst edits them too.
    ("GET", "/api/v1/customer-aliases"): REVIEW_READ,
    ("GET", "/api/v1/customer-aliases/unmapped"): REVIEW_READ,
    ("POST", "/api/v1/customer-aliases/bulk"): CASE_WORKERS,
}

# Placeholders that pass validation but name nothing that exists.
FILL = {
    "period": "2099-01",
    "source_type": "no_such_source",
    "key": "no_such_key",
    "role": "viewer",
}


def _url(path: str) -> str:
    return re.sub(r"\{([^}]+)\}", lambda m: FILL.get(m.group(1), "999999"), path)


def _operations(portal: Portal) -> list[tuple[str, str]]:
    schema = portal.app.openapi()
    return [
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    ]


def test_the_table_lists_every_route_and_only_real_ones(portal: Portal) -> None:
    assert set(TABLE) == set(_operations(portal))


@pytest.mark.parametrize("role", ROLES)
def test_each_role_gets_exactly_the_routes_of_its_table_row(portal: Portal, role: str) -> None:
    wrong = []
    # Signing out ends the session the other calls need, so it goes last.
    order = sorted(_operations(portal), key=lambda op: op == ("POST", "/api/v1/auth/logout"))
    with portal.client(role) as c:
        for method, path in order:
            status = c.request(method, _url(path)).status_code
            allowed = role in TABLE[(method, path)]
            if allowed and status in (401, 403):
                wrong.append(f"{method} {path}: expected through, got {status}")
            if not allowed and status != 403:
                wrong.append(f"{method} {path}: expected 403, got {status}")
    assert wrong == []


def test_the_walk_is_not_vacuous() -> None:
    # A table that names nothing would pass the role walk; it must cover the main groups.
    assert len(TABLE) >= 50
    assert sum(1 for roles in TABLE.values() if roles == ADMIN) >= 10
