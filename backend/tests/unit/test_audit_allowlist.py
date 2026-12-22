"""Audit allow-list (phase-5 spec): before/after carry only fields named per entity.

The NEVER sets are written by hand. A new column on an audited table fails the partition test
until someone decides, in this file, whether it may reach the audit log.
"""

import re

import pytest

from app.db.audit import ALLOWED, project
from app.db.models import AppUser, PasswordResetToken, Period, RecoveryCode, UserSession
from app.db.models.base import Base

MODELS: dict[str, type[Base]] = {
    "user": AppUser,
    "session": UserSession,
    "password_reset": PasswordResetToken,
    "recovery_code": RecoveryCode,
    "period": Period,
}

COMMON = {"id", "created_at", "updated_at"}

# Allowed fields that are not columns of the table: worked out by the caller.
DERIVED: dict[str, set[str]] = {
    "user": {"roles"},
    "session": set(),
    "password_reset": set(),
    "recovery_code": set(),
    "period": set(),
}

NEVER: dict[str, set[str]] = {
    "user": {"password_hash", "totp_secret_enc", "totp_last_step", "sso_subject"},
    "session": {"token_hash"},
    "password_reset": {"token_hash"},
    "recovery_code": {"code_hash"},
    "period": set(),
}

SECRET_WORDS = re.compile(r"hash|token|secret|password|code_hash|enc$|last_step", re.IGNORECASE)


def columns(entity: str) -> set[str]:
    return {c.name for c in MODELS[entity].__table__.columns}


def test_every_audited_entity_has_an_allow_list() -> None:
    assert set(ALLOWED) == set(MODELS)


@pytest.mark.parametrize("entity", sorted(MODELS))
def test_every_column_is_either_allowed_or_never(entity: str) -> None:
    allowed = set(ALLOWED[entity])
    assert allowed.isdisjoint(NEVER[entity])
    expected = columns(entity) | DERIVED[entity]
    assert allowed | NEVER[entity] == expected, (
        f"decide for {entity}: "
        f"{sorted(expected - allowed - NEVER[entity])} / "
        f"{sorted((allowed | NEVER[entity]) - expected)}"
    )


@pytest.mark.parametrize("entity", sorted(MODELS))
def test_no_secret_bearing_column_is_allowed(entity: str) -> None:
    leaked = [c for c in ALLOWED[entity] if SECRET_WORDS.search(c)]
    assert leaked == []


def test_user_allow_list_is_exactly_the_hand_written_one() -> None:
    assert set(ALLOWED["user"]) == (
        COMMON
        | {"email", "display_name", "is_active", "last_login_at", "totp_confirmed_at", "roles"}
    )


def test_session_never_reaches_the_token_and_recovery_codes_reach_nothing_secret() -> None:
    assert "token_hash" not in ALLOWED["session"]
    assert ALLOWED["recovery_code"] == frozenset(COMMON | {"user_id", "used_at"})


def test_project_keeps_only_allowed_fields() -> None:
    row = {
        "id": 7,
        "email": "a@example.com",
        "password_hash": "$argon2id$x",
        "totp_secret_enc": "gAAAA",
        "extra": 1,
    }
    assert project("user", row) == {"id": 7, "email": "a@example.com"}


def test_project_of_none_is_none_and_unknown_entity_is_refused() -> None:
    assert project("user", None) is None
    with pytest.raises(KeyError):
        project("customer_secret_thing", {"id": 1})
