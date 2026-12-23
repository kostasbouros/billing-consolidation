"""POST /imports (plan 6.2, Phase 3 spec): files in, one batch and one import job per file."""

import hashlib
import os
import stat
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from httpx2 import Response

from tests.api.portal import Portal

FIXTURES = Path(__file__).parents[1] / "fixtures"
THREE = ("invoice_3dt.xlsx", "ax.xlsx", "unit_listing.xlsx")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _files(*names: str, folder: Path = FIXTURES) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("files", (n, (folder / n).read_bytes(), XLSX)) for n in names]


def _upload(
    c: TestClient,
    files: list[Any],
    period: str = "2026-11",
    key: str | None = None,
    **form: str,
) -> Response:
    headers = {"Idempotency-Key": key} if key else {}
    response: Response = c.post(
        "/api/v1/imports", data={"period": period, **form}, files=files, headers=headers
    )
    return response


def _open(portal: Portal, period: str = "2026-11") -> None:
    with portal.client("billing_manager") as c:
        assert c.post("/api/v1/periods", json={"period": period}).status_code == 201


def test_three_files_in_one_request_become_three_batches_that_load(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        response = _upload(c, _files(*THREE))
    assert response.status_code == 202
    batches = response.json()["batches"]
    assert [b["file_name"] for b in batches] == list(THREE)

    assert portal.run_jobs() == 3
    rows = portal.query(
        "SELECT original_filename, status, source_type, uploaded_by FROM staging.import_batch "
        "ORDER BY id"
    )
    analyst = portal.user_ids["analyst"]
    assert rows == [
        ("invoice_3dt.xlsx", "needs_review", "invoice_3dt", analyst),
        ("ax.xlsx", "needs_review", "ax", analyst),
        ("unit_listing.xlsx", "needs_review", "unit_listing", analyst),
    ]


def test_the_original_is_stored_read_only_under_its_sha256(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        assert _upload(c, _files("ax.xlsx")).status_code == 202
    sha = hashlib.sha256((FIXTURES / "ax.xlsx").read_bytes()).hexdigest()
    stored = portal.upload_dir / f"{sha}.xlsx"
    assert stored.read_bytes() == (FIXTURES / "ax.xlsx").read_bytes()
    assert not os.stat(stored).st_mode & stat.S_IWRITE
    assert not list((portal.upload_dir / ".incoming").iterdir())


def test_a_file_already_imported_is_refused_with_the_earlier_batch(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        first = _upload(c, _files("ax.xlsx")).json()["batches"][0]["batch_id"]
        again = _upload(c, _files("ax.xlsx"))
    assert again.status_code == 409
    assert again.headers["content-type"] == "application/problem+json"
    assert again.json()["batch_id"] == first
    assert "ax.xlsx" in again.json()["title"]
    assert portal.query("SELECT count(*) FROM staging.import_batch") == [(1,)]


def test_one_bad_file_refuses_the_whole_request(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        response = _upload(c, [*_files("ax.xlsx"), ("files", ("old.xls", b"x", "x"))])
    assert response.status_code == 415
    assert "old.xls" in response.json()["title"]
    assert portal.query("SELECT count(*) FROM staging.import_batch") == [(0,)]


def test_a_file_over_the_size_limit_is_refused(portal: Portal) -> None:
    _open(portal)
    portal.query("UPDATE core.setting SET value = '1' WHERE key = 'upload_max_mb' RETURNING key")
    big = b"x" * (1024 * 1024 + 1)
    with portal.client("analyst") as c:
        response = _upload(c, [("files", ("big.csv", big, "text/csv"))])
    assert response.status_code == 413
    assert "big.csv" in response.json()["title"]


def test_a_failed_file_can_be_uploaded_again(portal: Portal) -> None:
    _open(portal, "2026-10")
    _open(portal, "2026-11")
    with portal.client("analyst") as c:
        assert _upload(c, _files("invoice_3dt.xlsx"), period="2026-10").status_code == 202
        portal.run_jobs()  # fails: the invoice is for November
        assert _upload(c, _files("invoice_3dt.xlsx"), period="2026-11").status_code == 202
    assert portal.query("SELECT status FROM staging.import_batch ORDER BY id") == [
        ("failed",),
        ("uploaded",),
    ]


def test_the_period_must_be_open_and_not_locked(portal: Portal) -> None:
    with portal.client("analyst") as c:
        assert _upload(c, _files("ax.xlsx")).status_code == 409
    _open(portal)
    portal.query("UPDATE core.period SET status = 'locked' RETURNING id")
    with portal.client("analyst") as c:
        locked = _upload(c, _files("ax.xlsx"))
    assert locked.status_code == 409
    assert "locked" in locked.json()["title"]


def test_the_same_idempotency_key_returns_the_first_answer(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        first = _upload(c, _files("ax.xlsx"), key="k-1")
        second = _upload(c, _files("ax.xlsx"), key="k-1")
        other = _upload(c, _files("unit_listing.xlsx"), key="k-1")
    assert (first.status_code, second.status_code) == (202, 202)
    assert second.json() == first.json()
    assert other.status_code == 422
    assert portal.query("SELECT count(*) FROM staging.import_batch") == [(1,)]


def test_an_ax_business_line_must_be_one_the_profile_knows(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        assert _upload(c, _files("ax.xlsx"), ax_entity="77").status_code == 422


def test_uploading_needs_imports_create(portal: Portal) -> None:
    _open(portal)
    with portal.client("viewer") as c:
        assert _upload(c, _files("ax.xlsx")).status_code == 403
