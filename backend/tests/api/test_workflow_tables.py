import asyncio

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import AppUser, Dashboard, DashboardShare, Role


async def _share(url: str, *, to_user: bool, to_role: bool) -> None:
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine).begin() as db:
            user = AppUser(email="a@example.test", display_name="A")
            role = Role(code="viewer", name="Viewer")
            db.add_all([user, role])
            await db.flush()
            board = Dashboard(owner_id=user.id, name="Mine", layout={"widgets": []})
            db.add(board)
            await db.flush()
            db.add(
                DashboardShare(
                    dashboard_id=board.id,
                    grantee_user_id=user.id if to_user else None,
                    grantee_role_id=role.id if to_role else None,
                    granted_by=user.id,
                )
            )
    finally:
        await engine.dispose()


def test_a_share_goes_to_one_user_or_one_role(db_url: str) -> None:
    asyncio.run(_share(db_url, to_user=True, to_role=False))


@pytest.mark.parametrize(("to_user", "to_role"), [(True, True), (False, False)])
def test_a_share_with_both_or_neither_grantee_is_refused(
    db_url: str, to_user: bool, to_role: bool
) -> None:
    with pytest.raises(IntegrityError, match="ck_dashboard_share_one_grantee"):
        asyncio.run(_share(db_url, to_user=to_user, to_role=to_role))
