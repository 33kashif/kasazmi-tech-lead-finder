"""Phase 9 automated tests: async Ollama client, loopback guard, model discovery,
missing model/connection/timeout handling, AI company analysis, Radar explanation
(score untouched), outreach draft generation with tones, deterministic fallback,
AI assistant chat, history DB persistence, and delete endpoint (100% mocked)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
import httpx
from sqlalchemy.orm import Session

from app.api.v1.ai import get_ollama_client
from app.core.config import Settings
from app.db.models import (
    AiInteraction,
    Company,
    OpportunityScore,
    OpportunitySignal,
    WebsiteAudit,
)
from app.db.repositories.company_repo import normalize_company_name
from app.main import app
from app.services.ai.ollama_client import OllamaClient, OllamaError, validate_loopback_base_url


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "ollama_enabled": True,
        "ollama_base_url": "http://127.0.0.1:11434",
        "ollama_model": "llama3.2:3b",
        "ollama_timeout": 10.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _seed_company(db_session: Session) -> Company:
    company = Company(
        legal_name="Skyline Maintenance Dubai",
        normalized_name=normalize_company_name("Skyline Maintenance Dubai"),
        industry="Maintenance",
        country="UAE",
        city="Dubai",
        website_url="http://skylinemaint.ae",
        website_domain="skylinemaint.ae",
        is_mock=False,
    )
    db_session.add(company)
    db_session.flush()
    db_session.add(
        OpportunitySignal(
            company_id=company.id,
            category="outdated_website",
            signal_code="audit_missing_https",
            title="Website not served over HTTPS",
            evidence_summary="Plain HTTP homepage detected.",
            source_url="http://skylinemaint.ae",
            base_points=20.0,
            confidence=0.9,
            is_verified=True,
            is_mock=False,
        )
    )
    db_session.add(
        OpportunityScore(
            company_id=company.id,
            total_score=72,
            priority_tier="warm",
            category_breakdown={"outdated_website": 18},
            summary_text="Warm lead due to missing HTTPS.",
            recommended_service="HTTPS & Modern Redesign",
            is_mock=False,
        )
    )
    db_session.add(
        WebsiteAudit(
            company_id=company.id,
            audited_url="http://skylinemaint.ae",
            audit_status="completed",
            has_https=False,
            mobile_friendly=False,
            broken_links_count=1,
            issues_json=[{"status": "confirmed_issue", "title": "Website not served over HTTPS"}],
            source_url="http://skylinemaint.ae",
            is_mock=False,
        )
    )
    db_session.commit()
    return company


def test_loopback_guard_blocks_external_ollama_urls() -> None:
    assert validate_loopback_base_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_loopback_base_url("http://localhost:11434") == "http://localhost:11434"
    try:
        validate_loopback_base_url("https://api.external-ai.example/v1")
    except OllamaError as exc:
        assert exc.code == "non_loopback_blocked"
    else:
        raise AssertionError("Expected non-loopback URL to be blocked")


def test_api_status_models_analysis_outreach_assistant_and_history_with_mocked_ollama(
    api_client: TestClient,
    db_session: Session,
) -> None:
    company = _seed_company(db_session)

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "llama3.2:3b", "size": 2_147_483_648, "modified_at": "2026-12-01T00:00:00Z"},
                        {"name": "qwen2.5:3b", "size": 1_900_000_000, "modified_at": "2026-12-02T00:00:00Z"},
                    ]
                },
            )
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode("utf-8"))
            if "outreach email" in body["prompt"].lower():
                return httpx.Response(
                    200,
                    json={
                        "response": "Subject: Improving Skyline Maintenance Dubai web security\n\nHi Skyline team,\nWe noticed your site uses plain HTTP.\n\nBest regards,\nKASAZMI TECH"
                    },
                )
            return httpx.Response(
                200,
                json={"response": "## Verified Facts Used\n- Skyline Maintenance Dubai uses plain HTTP."},
            )
        return httpx.Response(404)

    mock_client = OllamaClient(
        settings=_make_settings(),
        transport=httpx.MockTransport(ollama_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: mock_client
    try:
        # Status & model discovery
        st = api_client.get("/api/v1/ai/status")
        assert st.status_code == 200
        assert st.json()["ollama_running"] is True
        assert st.json()["model_available"] is True
        assert len(st.json()["available_models"]) == 2

        models = api_client.get("/api/v1/ai/models")
        assert models.status_code == 200
        assert models.json()[0]["name"] == "llama3.2:3b"

        # Missing model reported clearly
        st_missing = api_client.get("/api/v1/ai/status?model=nonexistent:9b")
        assert st_missing.status_code == 200
        assert st_missing.json()["ollama_running"] is True
        assert st_missing.json()["model_available"] is False

        # Company analysis via mocked Ollama
        analysis = api_client.post(
            "/api/v1/ai/analyze-company",
            json={"company_id": company.id},
        )
        assert analysis.status_code == 200
        a_body = analysis.json()
        assert a_body["engine_used"] == "ollama"
        assert a_body["is_fallback"] is False
        assert a_body["model_name"] == "llama3.2:3b"
        assert "Skyline Maintenance Dubai" in a_body["response_text"]

        # Opportunity explanation leaves Phase 3 deterministic score untouched!
        explain = api_client.post(
            "/api/v1/ai/explain-opportunity",
            json={"company_id": company.id},
        )
        assert explain.status_code == 200
        assert explain.json()["radar_score"] == 72
        assert "Score authority" in explain.json()["label"]

        # Outreach draft via mocked Ollama with tone
        outreach = api_client.post(
            "/api/v1/ai/generate-outreach",
            json={
                "company_id": company.id,
                "template_key": "website_redesign",
                "tone": "friendly",
            },
        )
        assert outreach.status_code == 200
        o_body = outreach.json()
        assert o_body["engine_used"] == "ollama"
        assert "Skyline Maintenance Dubai" in o_body["subject"]
        assert o_body["tone"] == "friendly"

        # Assistant chat
        chat = api_client.post(
            "/api/v1/ai/assistant",
            json={"question": "Why is this company a potential lead?", "company_id": company.id},
        )
        assert chat.status_code == 200
        assert chat.json()["engine_used"] == "ollama"

        # History persistence & deletion
        hist = api_client.get("/api/v1/ai/history")
        assert hist.status_code == 200
        items = hist.json()
        assert len(items) == 4

        del_res = api_client.delete(f"/api/v1/ai/history/{items[0]['id']}")
        assert del_res.status_code == 200
        assert len(api_client.get("/api/v1/ai/history").json()) == 3
    finally:
        app.dependency_overrides.pop(get_ollama_client, None)


def test_offline_and_timeout_gracefully_fall_back_to_deterministic_engine(
    api_client: TestClient,
    db_session: Session,
) -> None:
    company = _seed_company(db_session)

    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    offline_client = OllamaClient(
        settings=_make_settings(),
        transport=httpx.MockTransport(offline_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: offline_client
    try:
        st = api_client.get("/api/v1/ai/status")
        assert st.status_code == 200
        assert st.json()["ollama_running"] is False

        assert api_client.get("/api/v1/ai/models").json() == []

        # Company analysis falls back seamlessly
        res_an = api_client.post("/api/v1/ai/analyze-company", json={"company_id": company.id})
        assert res_an.status_code == 200
        assert res_an.json()["engine_used"] == "deterministic_fallback"
        assert res_an.json()["is_fallback"] is True
        assert res_an.json()["warning"] is not None
        assert "Verified Facts Used" in res_an.json()["response_text"]

        # Outreach falls back to Phase 8 template generator with tone
        res_out = api_client.post(
            "/api/v1/ai/generate-outreach",
            json={"company_id": company.id, "template_key": "website_redesign", "tone": "friendly"},
        )
        assert res_out.status_code == 200
        assert res_out.json()["is_fallback"] is True
        assert "Warm regards" in res_out.json()["body"]

        # Assistant chat answers from live DB snapshot
        res_chat = api_client.post(
            "/api/v1/ai/assistant",
            json={"question": "Which leads should we prioritize?"},
        )
        assert res_chat.status_code == 200
        assert "Skyline Maintenance Dubai" in res_chat.json()["response_text"]
        assert "72/100" in res_chat.json()["response_text"]
    finally:
        app.dependency_overrides.pop(get_ollama_client, None)

    # Timeout path test
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:3b"}]})
        raise httpx.ReadTimeout("Timed out", request=request)

    timeout_client = OllamaClient(
        settings=_make_settings(ollama_timeout=5.0),
        transport=httpx.MockTransport(timeout_handler),
    )
    app.dependency_overrides[get_ollama_client] = lambda: timeout_client
    try:
        res_to = api_client.post("/api/v1/ai/explain-opportunity", json={"company_id": company.id})
        assert res_to.status_code == 200
        assert res_to.json()["is_fallback"] is True
        assert "timed out" in (res_to.json()["warning"] or "").lower()
    finally:
        app.dependency_overrides.pop(get_ollama_client, None)

    # Confirm missing company returns 404 and DB rows persisted safely
    assert api_client.post("/api/v1/ai/analyze-company", json={"company_id": "missing"}).status_code == 404
    assert db_session.query(AiInteraction).count() == 4
