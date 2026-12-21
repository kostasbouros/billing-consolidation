"""Idempotent seed: permissions, roles, rules, import profiles, settings, first administrator.

Run with:  uv run python -m app.db.seed
ADMIN_EMAIL and ADMIN_PASSWORD create the first administrator; without them the rest is still
seeded. Running it again changes nothing: it never resets a password, and never overwrites a
rule set, profile or setting that already exists (later edits win).
"""

import asyncio
import logging
import os
import sys

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.passwords import hash_password
from app.auth.permissions import ADMINISTRATOR, PERMISSIONS, ROLES
from app.db.models.core import (
    AppUser,
    ImportProfile,
    Permission,
    Role,
    Rule,
    RuleSet,
    Setting,
    role_permission,
    user_role,
)
from app.imports.profiles import PROFILES, profile_to_json
from app.recon.rules import DEFAULT_RULES_DIR, read_rule_files

log = logging.getLogger("app.seed")

SETTINGS: dict[str, tuple[object, str]] = {
    "silent_unit_days": (90, "A unit with no data for more than this many days is silent"),
    "upload_max_mb": (50, "Largest file accepted by an upload, in MB"),
}


async def _seed_reference(db: AsyncSession) -> None:
    if await db.scalar(select(RuleSet.id).where(RuleSet.version == 1)) is None:
        rule_set = RuleSet(version=1, note="Seeded from app/recon/default_rules")
        db.add(rule_set)
        await db.flush()
        db.add_all(
            Rule(rule_set_id=rule_set.id, category=e.category, position=e.position, pattern=e.text)
            for e in read_rule_files(DEFAULT_RULES_DIR)
        )
    for profile in PROFILES:
        await db.execute(
            insert(ImportProfile)
            .values(source_type=profile.source, definition=profile_to_json(profile))
            .on_conflict_do_nothing(index_elements=["source_type"])
        )
    for key, (value, description) in SETTINGS.items():
        await db.execute(
            insert(Setting)
            .values(key=key, value=value, description=description)
            .on_conflict_do_nothing(index_elements=["key"])
        )


async def seed(
    sm: async_sessionmaker[AsyncSession], admin_email: str | None, admin_password: str | None
) -> None:
    async with sm.begin() as db:
        for code, description in PERMISSIONS.items():
            await db.execute(
                insert(Permission)
                .values(code=code, description=description)
                .on_conflict_do_nothing(index_elements=["code"])
            )
        for code, (name, perms) in ROLES.items():
            await db.execute(
                insert(Role)
                .values(code=code, name=name)
                .on_conflict_do_nothing(index_elements=["code"])
            )
            role_id = await db.scalar(select(Role.id).where(Role.code == code))
            for perm in perms:
                perm_id = await db.scalar(select(Permission.id).where(Permission.code == perm))
                await db.execute(
                    insert(role_permission)
                    .values(role_id=role_id, permission_id=perm_id)
                    .on_conflict_do_nothing()
                )
        await _seed_reference(db)

        if not admin_email or not admin_password:
            log.warning("seed: ADMIN_EMAIL or ADMIN_PASSWORD not set, no administrator created")
            return
        email = admin_email.strip()
        user = await db.scalar(select(AppUser).where(func.lower(AppUser.email) == email.lower()))
        if user is None:
            user = AppUser(
                email=email,
                display_name="Administrator",
                password_hash=hash_password(admin_password),
            )
            db.add(user)
            await db.flush()
            log.info("seed: created the administrator account")
        admin_role = await db.scalar(select(Role.id).where(Role.code == ADMINISTRATOR))
        await db.execute(
            insert(user_role).values(user_id=user.id, role_id=admin_role).on_conflict_do_nothing()
        )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    email, password = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if password and len(password) < 12:
        log.error("seed: ADMIN_PASSWORD must be at least 12 characters")
        return 2
    from app.db.engine import get_sessionmaker

    asyncio.run(seed(get_sessionmaker(), email, password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
