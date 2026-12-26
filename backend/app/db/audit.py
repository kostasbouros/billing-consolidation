"""Audit trail writer (phase-5 spec).

An allow-list per entity decides which fields may reach before/after: a field that is not named
here is dropped, so a new column is never audited by accident. record() adds the row to the
caller's own transaction, so it commits or rolls back with the change it describes.
Passwords, tokens, TOTP secrets, recovery codes and reset links are never on a list.
"""

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog

_COMMON = {"id", "created_at", "updated_at"}
_AGENT_MAX = 500

ALLOWED: dict[str, frozenset[str]] = {
    "user": frozenset(
        _COMMON
        | {"email", "display_name", "is_active", "last_login_at", "totp_confirmed_at", "roles"}
    ),
    "session": frozenset(_COMMON | {"user_id", "expires_at", "mfa_verified_at"}),
    "password_reset": frozenset(_COMMON | {"user_id", "expires_at", "used_at", "created_by"}),
    "recovery_code": frozenset(_COMMON | {"user_id", "used_at"}),
    # files, runs, exports and cases: how many a removal took, or kept (ADR 0009).
    "period": frozenset(
        _COMMON
        | {"period", "status", "locked_by", "locked_at", "files", "runs", "exports", "cases"}
    ),
    # email_hash is the SHA-256 of the e-mail, never the address (decided 2026-12-22).
    "login_attempt": frozenset(_COMMON | {"email_hash", "at", "succeeded"}),
    "import_batch": frozenset(
        _COMMON
        | {
            "source_type",
            "period",
            "original_filename",
            "sha256",
            "size_bytes",
            "ax_entity",
            "distributor_id",
            "detected_period",
            "snapshot_at",
            "row_count",
            "rejected_count",
            "status",
            "uploaded_by",
            "confirmed_by",
            "confirmed_at",
            "superseded_by",
            "runs",
            "exports",
            "cases",
            "matched_columns",  # how many a person chose (ADR 0010)
        }
    ),
    "run": frozenset(
        _COMMON
        | {
            "period",
            "status",
            "td_batch_ids",
            "ax_batch_ids",
            "unit_batch_id",
            "unit_batch_ids",
            "rule_set_id",
            "engine_version",
            "started_by",
            "started_at",
            "finished_at",
            "published_by",
            "published_at",
            "integrity_ok",
        }
    ),
    "job": frozenset(_COMMON | {"kind", "payload", "status", "created_by"}),
    "setting": frozenset(_COMMON | {"key", "value", "description"}),
    # The layout holds widget configs and filter values: business data, not secrets.
    "dashboard": frozenset(
        _COMMON
        | {
            "owner_id",
            "name",
            "layout",
            "schema_version",
            "is_system_default",
            "is_default_copy",
            "team",
        }
    ),
    "dashboard_share": frozenset(
        _COMMON | {"dashboard_id", "grantee_user_id", "grantee_role_id", "granted_by", "granted_at"}
    ),
    # subject_key is an IMEI for a device case; ids, state and resolution_code describe a bulk
    # change (phase-7 spec).
    "case": frozenset(
        _COMMON
        | {
            "subject_type",
            "opened_in_period",
            "state",
            "assignee_id",
            "due_date",
            "resolution_code",
            "ids",
        }
    ),
    "case_note": frozenset(_COMMON | {"case_id", "author_id"}),  # never the note text
    # Counts only: a device key is an IMEI, and a note may name people.
    "device_mark": frozenset(_COMMON | {"batch_id", "product", "status", "devices", "cases"}),
    # rules: how many the version holds; patterns may name customers, so they stay out.
    # The same goes for category names, so only their number is kept.
    "rule_set": frozenset(_COMMON | {"version", "note", "created_by", "rules", "categories"}),
    # Company names stay out; a bulk change records how many it confirmed and cleared.
    "customer_alias": frozenset(
        _COMMON | {"source", "customer_id", "match_type", "confirmed_by", "confirmed", "cleared"}
    ),
    # A distributor's name can be a company's, so it stays out, as category names do.
    "distributor": frozenset(_COMMON | {"removed_at"}),
    "ui_language": frozenset(_COMMON | {"code", "enabled"}),
    # translate: how many texts were sent to the AI.
    "ui_text": frozenset(_COMMON | {"lang", "key", "text", "source", "translate"}),
    # Counts only: what the retention job deleted, and the first month it kept.
    "retention": frozenset({"batches", "runs", "cases", "marks", "files", "before"}),
}


@dataclass(frozen=True, slots=True)
class Origin:
    """Where a request came from, as stored on its audit rows."""

    ip: str | None = None
    user_agent: str | None = None


def snapshot(row: Any) -> dict[str, Any]:
    """Every column of an ORM row, by column name; record() keeps only the allowed ones."""
    return {c.key: getattr(row, c.key) for c in row.__mapper__.column_attrs}


def project(entity: str, values: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The allowed fields of values for entity; an unknown entity is a KeyError."""
    allowed = ALLOWED[entity]
    if values is None:
        return None
    return {k: v for k, v in values.items() if k in allowed}


async def record(
    db: AsyncSession,
    *,
    actor_id: int | None,
    action: str,
    entity: str,
    entity_id: int | str | None = None,
    before: Mapping[str, Any] | None = None,
    after: Mapping[str, Any] | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
    origin: Origin | None = None,
) -> None:
    if origin is not None:
        ip, user_agent = origin.ip, origin.user_agent
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=None if entity_id is None else str(entity_id),
            before=_jsonable(project(entity, before)),
            after=_jsonable(project(entity, after)),
            ip=_valid_ip(ip),
            user_agent=None if user_agent is None else user_agent[:_AGENT_MAX],
        )
    )


def _valid_ip(ip: str | None) -> str | None:
    """A test client or a proxy may report a host name; only a real address is stored."""
    if ip is None:
        return None
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def _jsonable(values: dict[str, Any] | None) -> dict[str, Any] | None:
    if values is None:
        return None
    return {k: v.isoformat() if hasattr(v, "isoformat") else v for k, v in values.items()}
