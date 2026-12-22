"""Session refresh (phase-5 spec): POST /auth/refresh extends the session by the TTL, but never
past 24 hours from sign-in. Worked by hand: TTL 8 h, signed in at 09:00."""

import asyncio
from datetime import timedelta

from app.auth.service import AuthService, hash_token
from tests.unit.fakes import FakeAuthRepository, FakeClock

PASSWORD = "a-long-test-password"  # noqa: S105 - in-memory test user


def signed_in() -> tuple[AuthService, FakeAuthRepository, FakeClock, str]:
    repo, clock = FakeAuthRepository(), FakeClock()
    repo.add_user("a@example.test", PASSWORD)
    service = AuthService(repo, clock=clock, session_ttl_minutes=480)
    token = asyncio.run(service.login("a@example.test", PASSWORD))
    assert token is not None
    return service, repo, clock, token


def expiry(repo: FakeAuthRepository, token: str) -> object:
    return repo.sessions[hash_token(token)][1]


def test_a_refresh_moves_the_expiry_to_now_plus_the_ttl() -> None:
    service, repo, clock, token = signed_in()
    start = clock.now  # 09:00, expiry 17:00
    clock.advance(hours=2)  # 11:00
    assert asyncio.run(service.refresh(token)) == start + timedelta(hours=10)  # 19:00
    assert expiry(repo, token) == start + timedelta(hours=10)


def test_a_refresh_never_goes_past_24_hours_from_sign_in() -> None:
    service, repo, clock, token = signed_in()
    start = clock.now
    for _ in range(3):  # 16:00, 23:00, 06:00 next day: each before the expiry it extends
        clock.advance(hours=7)
        assert asyncio.run(service.refresh(token)) is not None
    # 06:00 + 8 h = 14:00 next day, past the cap of 09:00 next day.
    assert expiry(repo, token) == start + timedelta(hours=24)


def test_an_expired_or_unknown_session_cannot_be_refreshed() -> None:
    service, repo, clock, token = signed_in()
    clock.advance(hours=8)  # exactly the expiry: no longer valid
    assert asyncio.run(service.refresh(token)) is None
    assert asyncio.run(service.refresh("not-a-token")) is None


def test_only_a_token_of_the_form_the_service_makes_is_a_session_token() -> None:
    from app.auth.service import is_session_token

    service, _, _, token = signed_in()
    assert is_session_token(token)
    assert len(token) == 43  # token_urlsafe(32): 32 bytes, base64url, no padding
    for bad in ("", "x" * 42, "x" * 44, "a" * 42 + ";", "a" * 42 + "\n", "a" * 42 + "="):
        assert not is_session_token(bad), bad
