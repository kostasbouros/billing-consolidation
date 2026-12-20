from fastapi.testclient import TestClient

from app.api.v1.health import get_db_check
from app.main import create_app


def test_liveness_is_ok_without_a_database() -> None:
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def _client_with_db_check(check: object) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db_check] = lambda: check
    return TestClient(app)


def test_ready_when_database_answers() -> None:
    async def db_ok() -> None:
        return None

    response = _client_with_db_check(db_ok).get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok"}


def test_not_ready_when_database_fails() -> None:
    async def db_down() -> None:
        raise ConnectionRefusedError("postgres is down")

    response = _client_with_db_check(db_down).get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["database"] == "unavailable"
    assert "postgres is down" not in response.text  # no internals leak to callers
