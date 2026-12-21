"""Login rate limit and lockout (phase-5 spec): 5 failures per email or 20 per IP in 15 minutes."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.deps import get_auth_service
from app.auth.service import AuthService
from app.main import create_app
from tests.unit.fakes import FakeAuthRepository, FakeClock

EMAIL = "user@example.test"
PW = "correct-horse-battery"


@pytest.fixture
def repo() -> FakeAuthRepository:
    r = FakeAuthRepository()
    r.add_user(EMAIL, PW)
    return r


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(repo: FakeAuthRepository, clock: FakeClock) -> Iterator[TestClient]:
    app: FastAPI = create_app()
    service = AuthService(repo, clock=clock)
    app.dependency_overrides[get_auth_service] = lambda: service
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def attempt(client: TestClient, password: str, email: str = EMAIL):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_four_failures_then_the_right_password_still_works(client: TestClient) -> None:
    for _ in range(4):
        assert attempt(client, "wrong").status_code == 401

    assert attempt(client, PW).status_code == 204


def test_five_failures_lock_even_the_right_password_with_the_same_401(client: TestClient) -> None:
    wrong = attempt(client, "wrong")
    for _ in range(4):
        attempt(client, "wrong")

    locked = attempt(client, PW)

    assert locked.status_code == 401
    assert locked.json() == wrong.json()
    assert "set-cookie" not in locked.headers
    assert "retry-after" not in locked.headers


def test_the_lock_ends_after_fifteen_minutes(client: TestClient, clock: FakeClock) -> None:
    for _ in range(5):
        attempt(client, "wrong")
    clock.advance(minutes=14, seconds=59)
    assert attempt(client, PW).status_code == 401

    clock.advance(seconds=2)

    assert attempt(client, PW).status_code == 204


def test_a_success_clears_the_count(client: TestClient) -> None:
    for _ in range(4):
        attempt(client, "wrong")
    assert attempt(client, PW).status_code == 204

    for _ in range(4):
        attempt(client, "wrong")

    assert attempt(client, PW).status_code == 204


def test_attempts_made_while_locked_are_not_recorded(
    client: TestClient, repo: FakeAuthRepository
) -> None:
    for _ in range(5):
        attempt(client, "wrong")

    for _ in range(3):
        attempt(client, "wrong")

    assert len(repo.attempts) == 5


def test_an_unknown_email_is_counted_like_a_known_one(
    client: TestClient, repo: FakeAuthRepository
) -> None:
    for _ in range(5):
        assert attempt(client, "x", email="nobody@example.test").status_code == 401

    assert len(repo.attempts) == 5
    assert len({a[0] for a in repo.attempts}) == 1


def test_only_a_hash_of_the_email_is_stored(client: TestClient, repo: FakeAuthRepository) -> None:
    attempt(client, "wrong", email="  User@Example.TEST ")
    attempt(client, "wrong")

    stored = {a[0] for a in repo.attempts}
    assert len(stored) == 1  # trimmed and case-folded: one person, one key
    assert all("example" not in h and "@" not in h for h in stored)
    assert all(len(h) == 64 for h in stored)


def test_twenty_failures_from_one_address_get_429_with_retry_after(client: TestClient) -> None:
    for i in range(20):
        assert attempt(client, "wrong", email=f"user{i}@example.test").status_code == 401

    blocked = attempt(client, PW)

    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "900"
    assert "set-cookie" not in blocked.headers


def test_the_address_limit_ends_after_fifteen_minutes(client: TestClient, clock: FakeClock) -> None:
    for i in range(20):
        attempt(client, "wrong", email=f"user{i}@example.test")
    clock.advance(minutes=15, seconds=1)

    assert attempt(client, PW).status_code == 204
