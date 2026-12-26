"""Audit allow-list (phase-5 spec): before/after carry only fields named per entity.

The NEVER sets are written by hand. A new column on an audited table fails the partition test
until someone decides, in this file, whether it may reach the audit log.
"""

import re

import pytest

from app.db.audit import ALLOWED, project
from app.db.models import (
    AppUser,
    CaseNote,
    CustomerAlias,
    Dashboard,
    DashboardShare,
    DeviceMark,
    Distributor,
    ImportBatch,
    Job,
    LoginAttempt,
    PasswordResetToken,
    Period,
    ReconRun,
    RecoveryCode,
    ReviewCase,
    RuleSet,
    Setting,
    UiLanguage,
    UiText,
    UserSession,
)
from app.db.models.base import Base

MODELS: dict[str, type[Base]] = {
    "user": AppUser,
    "session": UserSession,
    "password_reset": PasswordResetToken,
    "recovery_code": RecoveryCode,
    "period": Period,
    "login_attempt": LoginAttempt,
    "import_batch": ImportBatch,
    "run": ReconRun,
    "job": Job,
    "setting": Setting,
    "dashboard": Dashboard,
    "dashboard_share": DashboardShare,
    "case": ReviewCase,
    "case_note": CaseNote,
    "device_mark": DeviceMark,
    "rule_set": RuleSet,
    "customer_alias": CustomerAlias,
    "distributor": Distributor,
    "ui_language": UiLanguage,
    "ui_text": UiText,
}

COMMON = {"id", "created_at", "updated_at"}

# Allowed fields that are not columns of the table: worked out by the caller.
DERIVED: dict[str, set[str]] = {
    "user": {"roles"},
    "session": set(),
    "password_reset": set(),
    "recovery_code": set(),
    "period": {"files", "runs", "exports", "cases"},  # counts of a deleted month
    "login_attempt": set(),
    # Counts of a removed file, and of the columns a person matched.
    "import_batch": {"runs", "exports", "cases", "matched_columns"},
    "run": set(),
    "job": set(),
    "setting": set(),
    "dashboard": set(),
    "dashboard_share": set(),
    "case": {"ids"},  # a bulk change lists the cases it touched
    "case_note": set(),
    "device_mark": {"devices", "cases"},  # counts of a change
    "rule_set": {"rules", "categories"},  # how many the version holds
    "customer_alias": {"confirmed", "cleared"},  # counts of a bulk change
    "distributor": set(),
    "ui_language": set(),
    "ui_text": {"translate"},  # the number of texts sent to the AI
}

NEVER: dict[str, set[str]] = {
    "user": {"password_hash", "totp_secret_enc", "totp_last_step", "sso_subject"},
    "session": {"token_hash"},
    "password_reset": {"token_hash"},
    "recovery_code": {"code_hash"},
    "period": set(),
    "login_attempt": {"ip"},  # already on the audit row itself
    # Parser detail, not a change anyone makes; column_match names the file's headings.
    "import_batch": {"sheet_names", "header_row", "column_match"},
    # totals: a large KPI blob kept on the run; integrity_failures may name devices.
    "run": {"totals", "integrity_failures"},
    # Worker state; last_error and result may hold file paths or row data.
    "job": {
        "attempts",
        "max_attempts",
        "run_after",
        "locked_by",
        "locked_at",
        "last_error",
        "result",
    },
    "setting": set(),
    # A layout holds widget configs and filter values (customer keys): business data, not secrets.
    "dashboard": set(),
    "dashboard_share": set(),
    "case": {"subject_key"},  # an IMEI for a device case
    "case_note": {"body"},  # free text may name people
    # An IMEI, free text, and what undo needs.
    "device_mark": {"device_key", "note", "case_id", "case_was"},
    "rule_set": set(),
    "customer_alias": {"raw_name", "normalised_key"},  # company names
    "distributor": {"name", "name_key", "region"},  # may be a company's name
    "ui_language": set(),
    "ui_text": {"english", "question"},  # the original and the AI's note, not a change
}

# Allowed although the name looks secret: the SHA-256 of the e-mail, decided 2026-12-22.
NOT_SECRET = {("login_attempt", "email_hash")}

SECRET_WORDS = re.compile(r"hash|token|secret|password|code_hash|enc$|last_step", re.IGNORECASE)


def columns(entity: str) -> set[str]:
    return {c.name for c in MODELS[entity].__table__.columns}


# Audited events that describe no single table row: their allow-lists are written here by hand.
TABLELESS = {"retention": {"batches", "runs", "cases", "marks", "files", "before"}}


def test_every_audited_entity_has_an_allow_list() -> None:
    assert set(ALLOWED) == set(MODELS) | set(TABLELESS)


def test_tableless_entities_carry_only_their_hand_written_fields() -> None:
    assert {e: set(ALLOWED[e]) for e in TABLELESS} == TABLELESS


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
    leaked = [
        c for c in ALLOWED[entity] if SECRET_WORDS.search(c) and (entity, c) not in NOT_SECRET
    ]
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
