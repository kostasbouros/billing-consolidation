"""CSRF (phase-5 spec): every write with a session needs X-CSRF-Token matching that session."""

from collections.abc import Iterator

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth.deps import get_auth_service, require
from app.auth.service import AuthService
from app.main import create_app
from tests.unit.fakes import FakeAuthRepository, FakeClock

EMAIL = "user@example.test"
PW = "correct-horse-battery"
LOGIN = {"email": EMAIL, "password": PW}


@pytest.fixture
def app() -> FastAPI:
    repo = FakeAuthRepository()
    repo.add_user(EMAIL, PW, {"users:manage"})
    service = AuthService(repo, clock=FakeClock())
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: service
    probe = APIRouter()

    @probe.post("/api/v1/_probe/write")
    async def write(user: object = Depends(require("users:manage"))) -> dict[str, str]:
        return {"ok": "yes"}

    @probe.delete("/api/v1/_probe/write")
    async def remove(user: object = Depends(require("users:manage"))) -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(probe)
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def signed_in(app: FastAPI) -> TestClient:
    c = TestClient(app, base_url="https://testserver")
    assert c.post("/api/v1/auth/login", json=LOGIN).status_code == 204
    return c


def test_login_sets_a_readable_csrf_cookie_and_me_returns_the_same_token(
    client: TestClient,
) -> None:
    response = client.post("/api/v1/auth/login", json=LOGIN)

    csrf_cookie = next(
        h for h in response.headers.get_list("set-cookie") if h.startswith("portal_csrf=")
    ).lower()
    assert "httponly" not in csrf_cookie
    assert "secure" in csrf_cookie and "samesite=lax" in csrf_cookie and "path=/;" in csrf_cookie
    token = client.cookies.get("portal_csrf")
    assert token
    assert client.get("/api/v1/auth/me").json()["csrf_token"] == token


def test_the_csrf_token_does_not_reveal_the_session_token(client: TestClient) -> None:
    client.post("/api/v1/auth/login", json=LOGIN)

    assert client.cookies.get("portal_csrf") != client.cookies.get("portal_session")
    session = client.cookies.get("portal_session")
    assert session
    assert session not in (client.cookies.get("portal_csrf") or "")


@pytest.mark.parametrize("method", ["POST", "DELETE"])
def test_a_write_with_a_session_but_no_token_is_403(app: FastAPI, method: str) -> None:
    with signed_in(app) as c:
        assert c.request(method, "/api/v1/_probe/write").status_code == 403


def test_a_write_with_a_wrong_token_is_403(app: FastAPI) -> None:
    with signed_in(app) as c:
        response = c.post("/api/v1/_probe/write", headers={"X-CSRF-Token": "not-it"})

        assert response.status_code == 403


def test_a_write_with_the_right_token_succeeds(app: FastAPI) -> None:
    with signed_in(app) as c:
        token = c.cookies.get("portal_csrf")
        assert token
        assert c.post("/api/v1/_probe/write", headers={"X-CSRF-Token": token}).status_code == 200
        assert c.delete("/api/v1/_probe/write", headers={"X-CSRF-Token": token}).status_code == 200


def test_another_sessions_token_is_refused(app: FastAPI) -> None:
    with signed_in(app) as first, signed_in(app) as second:
        other = first.cookies.get("portal_csrf")
        assert other

        response = second.post("/api/v1/_probe/write", headers={"X-CSRF-Token": other})

        assert response.status_code == 403


def test_reads_never_need_the_token(app: FastAPI) -> None:
    with signed_in(app) as c:
        assert c.get("/api/v1/auth/me").status_code == 200


def test_without_a_session_a_write_still_gets_401_not_403(client: TestClient) -> None:
    assert client.post("/api/v1/_probe/write").status_code == 401


def test_logout_needs_the_token_and_then_clears_both_cookies(app: FastAPI) -> None:
    with signed_in(app) as c:
        assert c.post("/api/v1/auth/logout").status_code == 403
        token = c.cookies.get("portal_csrf")
        assert token

        response = c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": token})

        assert response.status_code == 204
        cleared = " ".join(response.headers.get_list("set-cookie"))
        assert "portal_session=" in cleared and "portal_csrf=" in cleared


def test_the_csrf_check_adds_no_parameter_to_endpoints_that_do_not_read_a_cookie(
    app: FastAPI,
) -> None:
    schema = app.openapi()

    assert "x-csrf-token" not in str(schema).lower()
    for path in ("/api/v1/health", "/api/v1/health/ready", "/api/v1/auth/login"):
        for operation in schema["paths"][path].values():
            assert operation.get("parameters", []) == [], path
