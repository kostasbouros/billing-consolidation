"""Read endpoints for imports, issues, originals, profiles and jobs (plan 6.2, 6.4)."""

from tests.api.portal import Portal
from tests.api.test_upload_api import FIXTURES, THREE, _files, _open, _upload


def _three(portal: Portal) -> list[int]:
    _open(portal)
    with portal.client("analyst") as c:
        batches = _upload(c, _files(*THREE)).json()["batches"]
    portal.run_jobs()
    return [b["batch_id"] for b in batches]


def test_an_import_shows_what_was_loaded(portal: Portal) -> None:
    invoice, _, units = _three(portal)
    with portal.client("auditor") as c:
        body = c.get(f"/api/v1/imports/{invoice}").json()
        listing = c.get(f"/api/v1/imports/{units}").json()
    assert body["period"] == "2026-11"
    assert (body["source_type"], body["status"]) == ("invoice_3dt", "needs_review")
    assert (body["row_count"], body["rejected_count"], body["header_row"]) == (311, 0, 1)
    assert (body["detected_period"], body["sheet_names"]) == ("2026-11", ["November 2026"])
    assert body["uploaded_by"] == portal.user_ids["analyst"]
    assert listing["snapshot_at"] == "2026-11-26T09:02:00Z"


def test_imports_are_listed_newest_first_with_filters_and_a_cursor(portal: Portal) -> None:
    invoice, ax, units = _three(portal)
    with portal.client("viewer") as c:
        assert c.get("/api/v1/imports").status_code == 403
    with portal.client("analyst") as c:
        first = c.get("/api/v1/imports", params={"limit": 2}).json()
        second = c.get(
            "/api/v1/imports", params={"limit": 2, "cursor": first["next_cursor"]}
        ).json()
        only_ax = c.get("/api/v1/imports", params={"source_type": "ax"}).json()
        other_month = c.get("/api/v1/imports", params={"period": "2026-10"}).json()
    assert [b["id"] for b in first["items"]] == [units, ax]
    assert [b["id"] for b in second["items"]] == [invoice]
    assert second["next_cursor"] is None
    assert [b["id"] for b in only_ax["items"]] == [ax]
    assert other_month["items"] == []


def test_a_failed_import_lists_its_error(portal: Portal) -> None:
    _open(portal, "2026-10")
    with portal.client("analyst") as c:
        batch = _upload(c, _files("invoice_3dt.xlsx"), period="2026-10").json()["batches"][0]
        portal.run_jobs()
        issues = c.get(f"/api/v1/imports/{batch['batch_id']}/issues").json()
        job = c.get(f"/api/v1/jobs/{batch['job_id']}").json()
    assert [(i["severity"], i["code"]) for i in issues["items"]] == [("error", "period_mismatch")]
    assert (job["status"], job["kind"], job["last_error"]) == (
        "failed",
        "import_batch",
        f"PermanentJobError: batch {batch['batch_id']} failed: period_mismatch",
    )


def test_a_successful_job_reports_its_result(portal: Portal) -> None:
    _open(portal)
    with portal.client("analyst") as c:
        batch = _upload(c, _files("ax.xlsx")).json()["batches"][0]
        portal.run_jobs()
        job = c.get(f"/api/v1/jobs/{batch['job_id']}").json()
    assert job["status"] == "succeeded"
    assert job["result"] == {"batch_id": batch["batch_id"], "status": "needs_review", "rows": 233}


def test_the_original_can_be_downloaded_by_a_billing_manager_only(portal: Portal) -> None:
    _, ax, _ = _three(portal)
    with portal.client("analyst") as c:
        assert c.get(f"/api/v1/imports/{ax}/download").status_code == 403
    with portal.client("billing_manager") as c:
        response = c.get(f"/api/v1/imports/{ax}/download")
    assert response.status_code == 200
    assert response.content == (FIXTURES / "ax.xlsx").read_bytes()
    assert 'filename="ax.xlsx"' in response.headers["content-disposition"]


def test_a_missing_import_or_job_is_404(portal: Portal) -> None:
    with portal.client("administrator") as c:
        for path in ("/imports/999", "/imports/999/issues", "/imports/999/download", "/jobs/9"):
            assert c.get(f"/api/v1{path}").status_code == 404, path


def test_an_import_profile_is_readable(portal: Portal) -> None:
    with portal.client("analyst") as c:
        ax = c.get("/api/v1/import-profiles/ax").json()
        assert c.get("/api/v1/import-profiles/nope").status_code == 404
    with portal.client("viewer") as c:
        assert c.get("/api/v1/import-profiles/ax").status_code == 403
    assert ax["source_type"] == "ax"
    assert ax["definition"]["sheet_labels"] == {"41": "monitoring", "49": "subscriptions"}
