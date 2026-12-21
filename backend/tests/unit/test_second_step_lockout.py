"""Second-step attempts (phase-5 spec): wrong codes are counted apart from password failures, so
a correct password cannot reset the count. 5 wrong codes per account or 20 per address in 15
minutes lock the second step."""

import asyncio

import pytest

from app.auth.service import AuthService, TooManyAttempts, hash_email
from tests.unit.fakes import FakeAuthRepository, FakeClock

EMAIL = "admin@example.test"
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
def service(repo: FakeAuthRepository, clock: FakeClock) -> AuthService:
    return AuthService(repo, clock=clock)


def fail(service: AuthService, times: int, email: str = EMAIL, ip: str | None = None) -> None:
    for _ in range(times):
        asyncio.run(service.record_second_step(email, ip, succeeded=False))


def locked(service: AuthService, email: str = EMAIL, ip: str | None = None) -> bool:
    return asyncio.run(service.second_step_locked(email, ip))


def test_four_wrong_codes_do_not_lock(service: AuthService) -> None:
    fail(service, 4)

    assert locked(service) is False


def test_five_wrong_codes_lock(service: AuthService) -> None:
    fail(service, 5)

    assert locked(service) is True


def test_the_lock_ends_after_fifteen_minutes(service: AuthService, clock: FakeClock) -> None:
    fail(service, 5)
    clock.advance(minutes=14, seconds=59)
    assert locked(service) is True

    clock.advance(seconds=2)

    assert locked(service) is False


def test_a_right_code_clears_the_count(service: AuthService) -> None:
    fail(service, 4)
    asyncio.run(service.record_second_step(EMAIL, None, succeeded=True))
    fail(service, 4)

    assert locked(service) is False


def test_a_correct_password_does_not_clear_wrong_codes(service: AuthService) -> None:
    fail(service, 4)

    assert asyncio.run(service.login(EMAIL, PW)) is not None  # password sign-in succeeds
    fail(service, 1)

    assert locked(service) is True


def test_wrong_codes_do_not_lock_the_password_login(service: AuthService) -> None:
    fail(service, 5)

    assert asyncio.run(service.login(EMAIL, PW)) is not None


def test_second_step_failures_are_kept_under_their_own_hash(
    service: AuthService, repo: FakeAuthRepository
) -> None:
    fail(service, 1)

    stored = repo.attempts[0][0]
    assert stored != hash_email(EMAIL) and len(stored) == 64
    assert EMAIL not in stored


def test_the_email_is_trimmed_and_case_folded(service: AuthService) -> None:
    fail(service, 5, email="  Admin@Example.TEST ")

    assert locked(service) is True


def test_another_account_is_not_locked(service: AuthService) -> None:
    fail(service, 5)

    assert locked(service, "other@example.test") is False


def test_twenty_wrong_codes_from_one_address_refuse_that_address(service: AuthService) -> None:
    for i in range(20):
        fail(service, 1, email=f"user{i}@example.test", ip="203.0.113.9")

    with pytest.raises(TooManyAttempts) as caught:
        locked(service, "fresh@example.test", "203.0.113.9")

    assert caught.value.retry_after == 900
    assert locked(service, "fresh@example.test", "198.51.100.1") is False
