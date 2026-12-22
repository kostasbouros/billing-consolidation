"""A running API on the test database: one signed-in client per seeded role.

Users are named after their role (analyst@example.test, ...). Each holds that one role.
"""

import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_now, get_secret_box, get_sm, get_upload_dir
from app.auth.deps import get_auth_service
from app.auth.passwords import hash_password
from app.auth.secret_box import SecretBox
from app.auth.service import AuthService
from app.db import jobs
from app.db.auth_repository import SqlAuthRepository
from app.db.engine import APP_ROLE, connect_args
from app.db.exports import EXPORT_JOB, export_handler
from app.db.imports import IMPORT_JOB, import_handler
from app.db.models import AppUser, Role
from app.db.models.core import user_role
from app.db.run_job import run_handler
from app.db.runs import RUN_JOB
from app.db.seed import seed
from app.main import create_app

ROLES = ("administrator", "billing_manager", "analyst", "viewer", "auditor")
PASSWORD = "a-long-test-password"  # noqa: S105 - test users on a throwaway database
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
# A throwaway Fernet key for the test database; never used anywhere else.
TOTP_TEST_KEY = "ZmFrZS1rZXktZm9yLXRlc3RzLW9ubHktMDAwMDAwMDA="


class Portal:
    def __init__(self, db_url: str, upload_dir: Path) -> None:
        # NullPool: each asyncio.run() and the TestClient use their own event loop. The app's
        # own database role, as in production, so a test that needs more than it may fails.
        self.sm: async_sessionmaker[AsyncSession] = async_sessionmaker(
            create_async_engine(db_url, poolclass=NullPool, connect_args=connect_args(APP_ROLE)),
            expire_on_commit=False,
        )
        self.upload_dir = upload_dir
        self.user_ids: dict[str, int] = {}
        asyncio.run(self._setup())
        self.app = create_app()
        self.app.dependency_overrides[get_auth_service] = lambda: AuthService(
            SqlAuthRepository(self.sm)
        )
        self.app.dependency_overrides[get_sm] = lambda: self.sm
        self.app.dependency_overrides[get_upload_dir] = lambda: upload_dir
        self.app.dependency_overrides[get_now] = lambda: NOW
        self.app.dependency_overrides[get_secret_box] = lambda: SecretBox(TOTP_TEST_KEY)

    async def _setup(self) -> None:
        await seed(self.sm, None, None)
        password_hash = hash_password(PASSWORD)
        async with self.sm.begin() as db:
            for role in ROLES:
                user = AppUser(
                    email=f"{role}@example.test", display_name=role, password_hash=password_hash
                )
                db.add(user)
                await db.flush()
                role_id = await db.scalar(select(Role.id).where(Role.code == role))
                await db.execute(user_role.insert().values(user_id=user.id, role_id=role_id))
                self.user_ids[role] = user.id

    @contextmanager
    def client(self, role: str | None, *, mfa_done: bool = True) -> Iterator[TestClient]:
        """A client signed in as the role's user; None = not signed in.

        An administrator's session needs the second step. By default it is marked done straight
        in the database (a shortcut, so the other tests need not enrol); mfa_done=False leaves
        the raw session, for the tests of the second step itself."""
        with TestClient(self.app, base_url="https://testserver") as client:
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
