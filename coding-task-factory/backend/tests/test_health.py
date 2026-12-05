"""Tests for health check endpoints."""

from fastapi.testclient import TestClient


def test_api_v1_health_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == "Coding Task Factory"
    assert payload["version"] == "0.1.0"
    assert payload["database"]["connected"] is True
    assert payload["database"]["dialect"] == "sqlite"
    assert payload["ai_provider"]["provider"] == "unconfigured"
    assert payload["ai_provider"]["configured"] is False
    assert "timestamp" in payload


def test_root_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
