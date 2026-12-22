"""Recover an Administrator who lost their password or authenticator (phase-5 spec open_risks[1]).

Run on the server, where only someone with shell access can:

    python -m app.auth.reset_admin --email admin@example.com --totp
    python -m app.auth.reset_admin --email admin@example.com --password

--totp clears the authenticator and its recovery codes, so the next sign-in asks to enrol again.
--password prints a one-time set-password link, once; only its hash is stored. Either way all
the user's sessions end, and an audit row with no actor records it.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import get_settings
from app.db import audit, password_reset
from app.db import totp as totp_db
from app.db.models import AppUser, RecoveryCode, UserSession


class RecoveryRefused(Exception):
    """No such user, or not an administrator. The message names neither the e-mail nor the user."""


async def recover(
    sm: async_sessionmaker[AsyncSession],
    email: str,
    *,
    password: bool,
    totp: bool,
    now: datetime,
) -> str | None:
    """Do the recovery in one transaction; returns the set-password URL when password is set."""
    url = None
    async with sm.begin() as db:
        user = await db.scalar(
            select(AppUser)
            .where(func.lower(AppUser.email) == email.strip().lower())
            .with_for_update()
        )
        if user is None:
            raise RecoveryRefused("There is no user with that e-mail")
        if not await totp_db.is_administrator(db, user.id):
            raise RecoveryRefused("That user is not an administrator")
        if totp:
            before = audit.snapshot(user)
            user.totp_secret_enc = user.totp_confirmed_at = user.totp_last_step = None
            await db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
            await db.flush()
            await db.refresh(user)
            await audit.record(
                db,
                actor_id=None,
                action="admin.recover_totp",
                entity="user",
                entity_id=user.id,
                before=before,
                after=audit.snapshot(user),
            )
        if password:
            issued = await password_reset.issue(db, user.id, None, now)
            assert issued is not None  # the user was just found, under a row lock
            await audit.record(
                db,
                actor_id=None,
                action="admin.recover_password",
                entity="password_reset",
                entity_id=issued.row["id"],
                after=issued.row,
            )
            base = get_settings().public_base_url.rstrip("/")
            url = f"{base}/set-password#token={issued.token}"
        await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    return url


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.auth.reset_admin", description=__doc__.split("\n\n")[0]
    )
    parser.add_argument("--email", required=True, help="the administrator's e-mail")
    parser.add_argument("--password", action="store_true", help="print a set-password link")
    parser.add_argument("--totp", action="store_true", help="clear the authenticator")
    args = parser.parse_args(argv)
    if not (args.password or args.totp):
        parser.error("give --password, --totp or both")
    from app.db.engine import get_sessionmaker

    try:
        url = asyncio.run(
            recover(
                get_sessionmaker(),
                args.email,
                password=args.password,
                totp=args.totp,
                now=datetime.now(UTC),
            )
        )
    except RecoveryRefused as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.totp:
        print("The authenticator is cleared; the next sign-in asks to set it up again.")
    if url is not None:
        print("Set-password link (works once, for 24 hours; pass it on privately):")
        print(url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
