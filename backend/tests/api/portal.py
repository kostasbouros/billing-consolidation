"""A running API on the test database: one signed-in client per seeded role.

Users are named after their role (analyst@example.test, ...). Each holds that one role.
"""

import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_now, get_secret_box, get_sm, get_upload_dir
from app.auth.passwords import hash_password
from app.auth.secret_box import SecretBox
from app.db import jobs
from app.db.engine import APP_ROLE, connect_args
from app.db.exports import EXPORT_JOB, export_handler
from app.db.imports import IMPORT_JOB, import_handler
from app.db.models import AppUser, Role
from app.db.models.core import user_role
from app.db.run_job import run_handler
from app.db.runs import RUN_JOB
from app.db.seed import seed
from app.main import create_app

ROLES = ("administrator", "billing_manager", "analyst", "viewer", "operations", "auditor")
PASSWORD = "a-long-test-password"  # noqa: S105 - test users on a throwaway database
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
# A throwaway Fernet key for the test database; never used anywhere else.
TOTP_TEST_KEY = "ZmFrZS1rZXktZm9yLXRlc3RzLW9ubHktMDAwMDAwMDA="


def _sessions(db_url: str) -> async_sessionmaker[AsyncSession]:
    # NullPool: each asyncio.run() and the TestClient use their own event loop. The app's
    # own database role, as in production, so a test that needs more than it may fails.
    return async_sessionmaker(
        create_async_engine(db_url, poolclass=NullPool, connect_args=connect_args(APP_ROLE)),
        expire_on_commit=False,
    )


async def seed_portal(db_url: str) -> None:
    """The seed, and one user per role: what every Portal's database starts with."""
    sm = _sessions(db_url)
    await seed(sm, None, None)
    password_hash = hash_password(PASSWORD)
    async with sm.begin() as db:
        for role in ROLES:
            user = AppUser(
                email=f"{role}@example.test", display_name=role, password_hash=password_hash
            )
            db.add(user)
            await db.flush()
            role_id = await db.scalar(select(Role.id).where(Role.code == role))
            await db.execute(user_role.insert().values(user_id=user.id, role_id=role_id))


@lru_cache
def _shared_app() -> FastAPI:
    """One app per test process: building its routes takes longer than most tests. It keeps
    nothing between tests but the overrides, which each Portal replaces."""
    return create_app()


class Portal:
    """db_url is the test's own copy of a database prepared by seed_portal."""

    def __init__(self, db_url: str, upload_dir: Path) -> None:
        self.sm = _sessions(db_url)
        self.upload_dir = upload_dir
        emails = {f"{role}@example.test": role for role in ROLES}
        self.user_ids: dict[str, int] = {
            emails[email]: i for i, email in self.query("SELECT id, email FROM core.app_user")
        }
        self.app = _shared_app()
        self.app.dependency_overrides.clear()
        self.app.dependency_overrides[get_sm] = lambda: self.sm
        self.app.dependency_overrides[get_upload_dir] = lambda: upload_dir
        self.app.dependency_overrides[get_now] = lambda: NOW
        self.app.dependency_overrides[get_secret_box] = lambda: SecretBox(TOTP_TEST_KEY)

    @contextmanager
    def client(self, role: str | None, *, mfa_done: bool = True) -> Iterator[TestClient]:
        """A client signed in as the role's user; None = not signed in.

        An administrator's session needs the second step. By default it is marked done straight
        in the database (a shortcut, so the other tests need not enrol); mfa_done=False leaves
        the raw session, for the tests of the second step itself."""
        # Not `with TestClient(...)`: that runs FastAPI's startup, which works out every route
        # again (0.3 s a client). The app has no startup code of its own; if it gets some, put
        # `with` back.
        client = TestClient(self.app, base_url="https://testserver")
        try:
            if role is not None:
                response = client.post(
                    "/api/v1/auth/login",
                    json={"email": f"{role}@example.test", "password": PASSWORD},
                )
                assert response.status_code == 204
                if role == "administrator" and mfa_done:
                    self.query(
                        "UPDATE core.user_session SET mfa_verified_at = now() "
                        "WHERE user_id = :i RETURNING id",
                        i=self.user_ids[role],
                    )
                # Every write needs the CSRF token (phase-5 spec): send it on all requests.
                client.headers["X-CSRF-Token"] = client.cookies.get("portal_csrf") or ""
            yield client
        finally:
            client.close()

    def run_jobs(self) -> int:
        """Run queued jobs until none is due; returns how many ran."""

        async def drain() -> int:
            handlers = {
                IMPORT_JOB: import_handler(self.upload_dir),
                RUN_JOB: run_handler(),
                EXPORT_JOB: export_handler(self.upload_dir),
            }
            ran = 0
            while await jobs.process_one(self.sm, handlers, "test", now=NOW, rand=lambda: 0.0):
                ran += 1
            return ran

        return asyncio.run(drain())

    def audit(self) -> list[dict[str, Any]]:
        """Every audit row, oldest first, as dicts."""
        keys = ("action", "entity", "entity_id", "actor_id", "before", "after", "ip", "user_agent")
        rows = self.query(
            "SELECT action, entity, entity_id, actor_id, before, after, ip, user_agent "
            "FROM audit.audit_log ORDER BY id"
        )
        out = []
        for r in rows:
            row = dict(zip(keys, r, strict=True))
            for k in ("before", "after"):
                if isinstance(row[k], str):
                    row[k] = json.loads(row[k])
            out.append(row)
        return out

    def query(self, sql: str, **params: Any) -> list[Any]:
        from sqlalchemy import text

        async def go() -> list[Any]:
            async with self.sm.begin() as db:  # commits, so UPDATE ... RETURNING sticks
                return [tuple(r) for r in await db.execute(text(sql), params)]

        return asyncio.run(go())
