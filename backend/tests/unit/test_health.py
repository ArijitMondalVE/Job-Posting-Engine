from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "automated-job-engine-api"


def test_database_health_returns_ok_when_connected() -> None:
    with patch("app.api.v1.health.check_database_connection", new_callable=AsyncMock):
        response = client.get("/api/v1/health/database")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "dependency": "postgresql", "detail": None}


def test_database_health_returns_503_when_unavailable() -> None:
    with patch(
        "app.api.v1.health.check_database_connection",
        new_callable=AsyncMock,
        side_effect=ConnectionError("db down"),
    ):
        response = client.get("/api/v1/health/database")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["dependency"] == "postgresql"


def test_redis_health_returns_ok_when_connected() -> None:
    mock_client = AsyncMock()
    mock_client.ping = AsyncMock(return_value=True)
    mock_client.aclose = AsyncMock()
    with patch("app.api.v1.health.aioredis.from_url", return_value=mock_client):
        response = client.get("/api/v1/health/redis")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "dependency": "redis", "detail": None}


def test_redis_health_returns_503_when_unavailable() -> None:
    mock_client = AsyncMock()
    mock_client.ping = AsyncMock(side_effect=ConnectionError("redis down"))
    mock_client.aclose = AsyncMock()
    with patch("app.api.v1.health.aioredis.from_url", return_value=mock_client):
        response = client.get("/api/v1/health/redis")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["dependency"] == "redis"
