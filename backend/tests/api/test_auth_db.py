import asyncio
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.deps import get_auth_service
from app.auth.service import AuthService
from app.db.auth_repository import SqlAuthRepository
from app.db.seed import seed
from app.main import create_app
from tests.unit.fakes import FakeClock

ADMIN = "Admin@Example.test"
PW = "a-long-admin-password"


async def _count(url: str, sql: str) -> int:
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        value = (await conn.execute(text(sql))).scalar_one()
    await engine.dispose()
    return int(value)


def _sessionmaker(url: str) -> async_sessionmaker:  # type: ignore[type-arg]
    # NullPool: each asyncio.run() is a new event loop, so connections must not be reused.
    return async_sessionmaker(create_async_engine(url, poolclass=NullPool), expire_on_commit=False)


def test_seed_is_idempotent_and_never_overwrites_the_password(db_url: str) -> None:
    sm = _sessionmaker(db_url)
    asyncio.run(seed(sm, ADMIN, PW))
    asyncio.run(seed(sm, ADMIN, "a-different-password"))

    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.app_user")) == 1
    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.user_role")) == 1
    service = AuthService(SqlAuthRepository(sm))
    assert asyncio.run(service.login(ADMIN, PW)) is not None
    assert asyncio.run(service.login(ADMIN, "a-different-password")) is None


def test_session_round_trip_with_permissions_and_expiry(db_url: str) -> None:
    sm = _sessionmaker(db_url)
    asyncio.run(seed(sm, ADMIN, PW))
    clock = FakeClock(datetime(2026, 12, 20, 9, 0, tzinfo=UTC))
    service = AuthService(SqlAuthRepository(sm), clock=clock, session_ttl_minutes=30)

    token = asyncio.run(service.login("admin@example.TEST", PW))  # email is case-insensitive
    assert token is not None
    user = asyncio.run(service.user_for_token(token))
    assert user is not None and user.email == ADMIN
    assert "users:manage" in user.permissions

    clock.advance(minutes=30)
    assert asyncio.run(service.user_for_token(token)) is None

    clock.now = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    asyncio.run(service.logout(token))
    assert asyncio.run(service.user_for_token(token)) is None
    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.user_session")) == 0


async def _mark_sessions_verified(sm: async_sessionmaker) -> None:  # type: ignore[type-arg]
    async with sm.begin() as db:
        await db.execute(text("UPDATE core.user_session SET mfa_verified_at = now()"))


def test_login_over_http_against_postgres(db_url: str) -> None:
    sm = _sessionmaker(db_url)
    asyncio.run(seed(sm, ADMIN, PW))
    app = create_app()
    app.dependency_overrides[get_auth_service] = lambda: AuthService(SqlAuthRepository(sm))

    with TestClient(app, base_url="https://testserver") as client:
        assert client.get("/api/v1/auth/me").status_code == 401
        assert (
            client.post("/api/v1/auth/login", json={"email": ADMIN, "password": PW}).status_code
            == 204
        )
        # An administrator's session is gated until the second step: nothing is listed yet.
        gated = client.get("/api/v1/auth/me").json()
        assert gated["permissions"] == [] and gated["mfa"] == "enrolment_required"
        asyncio.run(_mark_sessions_verified(sm))
        # The administrator holds the whole catalogue (phase-3 to phase-5 specs), sorted.
        assert client.get("/api/v1/auth/me").json()["permissions"] == [
            "audit:read",
            "cases:read",
            "cases:work",
            "dashboards:create",
            "dashboards:edit_default",
            "dashboards:read",
            "dashboards:share",
            "distributors:edit",
            "exports:create",
            "imports:confirm",
            "imports:create",
            "imports:delete",
            "imports:download",
            "imports:read",
            "jobs:read",
            "lists:export",
            "mappings:edit",
            "mappings:read",
            "periods:create",
            "periods:delete",
            "periods:lock",
            "periods:read",
            "periods:unlock",
            "profiles:read",
            "roles:read",
            "rules:edit",
            "rules:read",
            "runs:create",
            "runs:publish",
            "runs:read",
            "settings:edit",
            "settings:read",
            "texts:edit",
            "users:manage",
        ]


def test_seed_without_an_admin_still_creates_roles_and_permissions(db_url: str) -> None:
    asyncio.run(seed(_sessionmaker(db_url), None, None))

    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.app_user")) == 0
    # The five roles of plan 6.5 (phase-3 spec) and Operations (ADR 0006, 2026-12-23).
    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.role")) == 6
    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.role_permission")) >= 1


def test_lockout_counts_in_postgres_and_stores_no_email(db_url: str) -> None:
    sm = _sessionmaker(db_url)
    asyncio.run(seed(sm, ADMIN, PW))
    clock = FakeClock(datetime(2026, 12, 20, 9, 0, tzinfo=UTC))
    service = AuthService(SqlAuthRepository(sm), clock=clock)

    for _ in range(5):
        assert asyncio.run(service.login(ADMIN, "wrong", "203.0.113.7")) is None
    assert asyncio.run(service.login(ADMIN, PW, "203.0.113.7")) is None  # locked
    assert asyncio.run(_count(db_url, "SELECT count(*) FROM core.login_attempt")) == 5
    assert (
        asyncio.run(
            _count(db_url, "SELECT count(*) FROM core.login_attempt WHERE email_hash ~* 'admin'")
        )
        == 0
    )
    assert (
        asyncio.run(
            _count(db_url, "SELECT count(*) FROM core.login_attempt WHERE host(ip) = '203.0.113.7'")
        )
        == 5
    )

    clock.advance(minutes=15, seconds=1)
    assert asyncio.run(service.login(ADMIN, PW, "203.0.113.7")) is not None


def test_a_failure_after_a_success_counts_from_zero_in_postgres(db_url: str) -> None:
    sm = _sessionmaker(db_url)
    asyncio.run(seed(sm, ADMIN, PW))
    service = AuthService(SqlAuthRepository(sm), clock=FakeClock())

    for _ in range(4):
        asyncio.run(service.login(ADMIN, "wrong"))
    assert asyncio.run(service.login(ADMIN, PW)) is not None
    for _ in range(4):
        asyncio.run(service.login(ADMIN, "wrong"))

    assert asyncio.run(service.login(ADMIN, PW)) is not None
