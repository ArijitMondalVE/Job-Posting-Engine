from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_openapi_schema_available() -> None:
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert "/api/v1/health" in data["paths"]
    assert "/api/v1/health/database" in data["paths"]
    assert "/api/v1/health/redis" in data["paths"]
