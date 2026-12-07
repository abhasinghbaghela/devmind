from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app

client = TestClient(app)


def test_health_returns_200_when_database_is_connected() -> None:
    """Integration test: verifies FastAPI reaches live PostgreSQL and returns 200."""
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "devmind-api",
        "database": "connected",
    }


def test_health_returns_503_when_database_is_unavailable(monkeypatch) -> None:
    """Unit test: simulates a database failure without stopping Docker."""

    def fake_failing_db_check() -> bool:
        raise SQLAlchemyError("Simulated connection failure")

    # Replace check_database_connection inside app.main for this test only
    monkeypatch.setattr("app.main.check_database_connection", fake_failing_db_check)

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "service": "devmind-api",
        "database": "disconnected",
    }
