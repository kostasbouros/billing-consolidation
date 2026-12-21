from collections.abc import Iterator

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth.deps import get_auth_service, require
from app.auth.service import AuthService
from app.main import create_app
from tests.unit.fakes import FakeAuthRepository, FakeClock

ADMIN = "admin@example.test"
ADMIN_PW = "admin-password-1"


@pytest.fixture
def repo() -> FakeAuthRepository:
    r = FakeAuthRepository()
    r.add_user(ADMIN, ADMIN_PW, {"users:manage"})
    return r


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def app(repo: FakeAuthRepository, clock: FakeClock) -> FastAPI:
    app = create_app()
    service = AuthService(repo, clock=clock, session_ttl_minutes=60)
    app.dependency_overrides[get_auth_service] = lambda: service
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def login(client: TestClient, email: str = ADMIN, password: str = ADMIN_PW) -> int:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    status: int = response.status_code
    return status


def test_me_without_a_session_is_401(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_login_sets_an_httponly_cookie_and_me_returns_the_user(client: TestClient) -> None:
    response = client.post("/api/v1/auth/login", json={"email": ADMIN, "password": ADMIN_PW})

    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "secure" in cookie
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == ADMIN
    assert me.json()["permissions"] == ["users:manage"]
    assert "password" not in me.text


def test_wrong_password_and_unknown_email_give_the_same_401(client: TestClient) -> None:
    wrong = client.post("/api/v1/auth/login", json={"email": ADMIN, "password": "nope"})
    unknown = client.post("/api/v1/auth/login", json={"email": "x@y.test", "password": "nope"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.headers["content-type"] == "application/problem+json"
    assert "set-cookie" not in wrong.headers


def test_inactive_user_cannot_log_in(client: TestClient, repo: FakeAuthRepository) -> None:
    repo.add_user("gone@example.test", "pw-123456", is_active=False)

    assert login(client, "gone@example.test", "pw-123456") == 401


def test_logout_ends_the_session_on_the_server(
    client: TestClient, repo: FakeAuthRepository
) -> None:
    login(client)
    token = client.cookies.get("portal_session")
    assert token

    csrf = {"X-CSRF-Token": client.cookies.get("portal_csrf") or ""}
    assert client.post("/api/v1/auth/logout", headers=csrf).status_code == 204

    assert repo.sessions == {}
    client.cookies.set("portal_session", token, path="/api")  # replaying the old cookie fails
    assert client.get("/api/v1/auth/me").status_code == 401


def test_session_expires_after_its_ttl(client: TestClient, clock: FakeClock) -> None:
    login(client)
    clock.advance(minutes=59)
    assert client.get("/api/v1/auth/me").status_code == 200

    clock.advance(minutes=1)
    assert client.get("/api/v1/auth/me").status_code == 401


def test_a_made_up_session_token_is_401(client: TestClient) -> None:
    client.cookies.set("portal_session", "forged-token", path="/api")

    assert client.get("/api/v1/auth/me").status_code == 401


def _guarded_app(app: FastAPI) -> FastAPI:
    probe = APIRouter()

    @probe.get("/api/v1/_probe/users")
    async def users_only(user: object = Depends(require("users:manage"))) -> dict[str, str]:
        return {"ok": "yes"}

    @probe.get("/api/v1/_probe/audit")
    async def audit_only(user: object = Depends(require("audit:read"))) -> dict[str, str]:
        return {"ok": "yes"}

    app.include_router(probe)
    return app


def test_require_gives_401_403_or_200(app: FastAPI) -> None:
    with TestClient(_guarded_app(app), base_url="https://testserver") as c:
        assert c.get("/api/v1/_probe/users").status_code == 401

        login(c)

        assert c.get("/api/v1/_probe/users").status_code == 200
        assert c.get("/api/v1/_probe/audit").status_code == 403
