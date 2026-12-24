"""Every endpoint declares its permission with Depends(require(...)) (CLAUDE.md).

Checked through the public surface: each operation in the OpenAPI document, called without a
session, must answer 401. The require() guard runs before the body is read, so no database
and no valid body is needed.
"""

import re

from fastapi.testclient import TestClient

from app.api.deps import get_sm
from app.main import create_app

# Reachable without signing in, on purpose.
PUBLIC = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/ready"),
    ("POST", "/api/v1/auth/login"),
    # The sign-in page is translated too.
    ("GET", "/api/v1/ui-texts"),
    # Proved by a one-time token in the body, not by a session.
    ("POST", "/api/v1/auth/password/reset"),
    # Clears the cookie even when the session has already expired; reveals nothing.
    ("POST", "/api/v1/auth/logout"),
}


def _operations() -> list[tuple[str, str]]:
    schema = create_app().openapi()
    return [
        (method.upper(), path)
        for path, item in schema["paths"].items()
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    ]


def _opened() -> None:
    raise AssertionError("a request without a session opened a database session")


def _no_database() -> object:
    # Handing out the session factory is fine; opening a session from it is not.
    return _opened


def test_every_endpoint_but_health_and_login_needs_a_signed_in_user() -> None:
    open_ = []
    app = create_app()
    app.dependency_overrides[get_sm] = _no_database
    with TestClient(app, base_url="https://testserver", raise_server_exceptions=False) as client:
        for method, path in _operations():
            if (method, path) in PUBLIC:
                continue
            response = client.request(method, re.sub(r"\{[^}]+\}", "1", path))
            if response.status_code != 401:
                open_.append(f"{method} {path} -> {response.status_code}")
    assert open_ == []


def test_the_walk_sees_the_import_routes() -> None:
    # Guards against a walk that finds nothing and passes vacuously.
    assert {
        ("POST", "/api/v1/imports"),
        ("GET", "/api/v1/imports/{batch_id}/download"),
        ("POST", "/api/v1/runs"),
        ("GET", "/api/v1/runs/{run_id}"),
    } <= set(_operations())
