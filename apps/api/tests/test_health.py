from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import Settings, create_app


def test_health_when_database_is_ready():
    with TestClient(create_app(Settings(), probe=lambda: None)) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"status": "ok", "database": "ready"}


def test_health_when_database_is_unavailable():
    def unavailable():
        raise OperationalError(None, None, Exception("private connection details"))

    with TestClient(create_app(Settings(), probe=unavailable)) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}


def test_health_allows_configured_web_origin():
    origin = "http://localhost:5173"
    with TestClient(create_app(Settings(web_origin=origin), probe=lambda: None)) as client:
        allowed = client.get("/api/v1/health", headers={"Origin": origin})
        other = client.get("/api/v1/health", headers={"Origin": "http://example.org"})
    assert allowed.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-origin" not in other.headers
