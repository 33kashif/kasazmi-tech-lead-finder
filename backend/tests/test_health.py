"""Tests verifying FastAPI health, roadmap, CORS, and error handling."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app

client = TestClient(app)


def test_root_endpoint_returns_service_metadata() -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["health_endpoint"] == "/api/v1/health"
    assert body["docs_endpoint"] == "/docs"
    assert "KASAZMI TECH" in body["service"]


def test_health_endpoint_reports_zero_budget_status() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["phase"] == 9
    assert body["budget_mode"] == "zero-budget"
    assert body["data_mode"] in {"mock", "live"}
    assert body["ollama_enabled"] is False
    assert "deterministic-rules" in body["ai_engine"]
    assert "sqlite" in body["database_status"]
    assert body["timestamp_utc"]


def test_roadmap_endpoint_contains_ten_phases() -> None:
    response = client.get("/api/v1/roadmap")
    assert response.status_code == 200
    body = response.json()
    assert body["current_phase"] == 9
    assert body["zero_budget"] is True
    assert len(body["phases"]) == 10
    assert body["phases"][0]["status"] == "complete"
    assert body["phases"][1]["status"] == "complete"
    assert body["phases"][2]["status"] == "complete"
    assert body["phases"][3]["status"] == "complete"
    assert body["phases"][4]["status"] == "complete"
    assert body["phases"][5]["status"] == "complete"
    assert body["phases"][6]["status"] == "complete"
    assert body["phases"][7]["status"] == "complete"
    assert body["phases"][8]["status"] == "in_progress"
    assert body["phases"][2]["title"] == "Opportunity Radar (Test Data)"


def test_cors_allows_configured_local_frontend_origin() -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_unknown_route_returns_404() -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404


def test_settings_rejects_empty_cors_origins() -> None:
    try:
        Settings(cors_origins=" , ")
    except ValueError as exc:
        assert "CORS_ORIGINS" in str(exc)
    else:
        raise AssertionError("Expected ValueError for blank CORS_ORIGINS")
