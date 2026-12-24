"""Phase 10 End-to-End integration, persistence, empty-DB, and security hardening tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import Company, OpportunitySignal, WebsiteAudit
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.discovery_repo import DiscoveryRepository
from app.db.repositories.radar_repo import RadarRepository
from app.db.session import create_db_engine
from app.services.connectors.osm_overpass import DiscoveredBusiness


def test_security_headers_and_production_cors_wildcard_blocked(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "geolocation=()" in (res.headers.get("permissions-policy") or "")

    # Wildcard CORS forbidden when APP_ENV=production
    try:
        Settings(app_env="production", cors_origins="*")
    except ValueError as exc:
        assert "production" in str(exc).lower()
    else:
        raise AssertionError("Expected wildcard CORS_ORIGINS='*' to fail in production mode")

    # Development mode allows local origin cleanly
    dev_cfg = Settings(app_env="development", cors_origins="http://127.0.0.1:5173")
    assert dev_cfg.cors_origins_list == ["http://127.0.0.1:5173"]


def test_empty_database_endpoints_return_clean_empty_responses(api_client: TestClient) -> None:
    """Fresh empty database must never crash any list, stats, or dashboard endpoint."""
    for path in (
        "/api/v1/health",
        "/api/v1/roadmap",
        "/api/v1/companies",
        "/api/v1/radar/opportunities",
        "/api/v1/radar/duplicates",
        "/api/v1/discovery/businesses",
        "/api/v1/discovery/stats",
        "/api/v1/audits",
        "/api/v1/opportunities",
        "/api/v1/contacts",
        "/api/v1/crm/dashboard",
        "/api/v1/crm/leads",
        "/api/v1/crm/follow-ups",
        "/api/v1/ai/history",
    ):
        res = api_client.get(path)
        assert res.status_code == 200, f"{path} returned {res.status_code}: {res.text}"


def test_audit_pdf_path_traversal_guard_ignores_external_path(
    db_session: Session,
    tmp_path: Path,
) -> None:
    company = Company(
        legal_name="Safe PDF Co",
        normalized_name="safe pdf co",
        country="UAE",
        city="Dubai",
        website_url="https://safepdf.example",
        is_mock=True,
    )
    db_session.add(company)
    db_session.flush()

    secret_file = tmp_path / "outside_secret.txt"
    secret_file.write_text("do-not-serve", encoding="utf-8")

    audit = WebsiteAudit(
        company_id=company.id,
        audited_url="https://safepdf.example",
        audit_status="completed",
        overall_health_score=80,
        source_url="https://safepdf.example",
        report_path=str(secret_file),
        is_mock=True,
    )
    db_session.add(audit)
    db_session.commit()

    reports_dir = tmp_path / "reports"
    out = AuditRepository(db_session).ensure_pdf_report(audit.id, output_dir=reports_dir)
    assert out is not None
    assert out.resolve() != secret_file.resolve()
    assert out.resolve().is_relative_to(reports_dir.resolve())
    assert out.suffix == ".pdf"


def test_complete_end_to_end_lead_journey_and_db_restart_persistence(
    api_client: TestClient,
    db_session: Session,
    test_db_url: str,
) -> None:
    """Walk the full Phases 1-9 user journey and verify persistence across engine restart."""
    # 1. Discover business in Dubai (mocked OSM payload)
    disc_repo = DiscoveryRepository(db_session)
    disc_res = disc_repo.persist_osm_results(
        [
            DiscoveredBusiness(
                osm_id="node/777888",
                legal_name="Al Noor Facilities Dubai LLC",
                industry="cleaning",
                city="Dubai",
                country="UAE",
                full_address="Business Bay, Dubai, UAE",
                latitude=25.1865,
                longitude=55.2644,
                website_url="http://alnoor-facilities.example",
                website_status="unchecked",
                public_phone="+971 4 555 0101",
                public_contact_email="info@alnoor-facilities.example",
                osm_url="https://www.openstreetmap.org/node/777888",
                raw_tags={"office": "company", "name": "Al Noor Facilities Dubai LLC"},
            )
        ],
        query_params={"city": "Dubai", "country": "UAE"},
        from_cache=False,
    )
    assert disc_res["companies_created"] == 1

    # 2. Retrieve discovered company via API
    biz_list = api_client.get("/api/v1/discovery/businesses?data_type=real").json()
    assert biz_list["total"] == 1
    company_id = biz_list["items"][0]["id"]

    # 3. Add verified website audit issue + calculate Opportunity Radar score
    db_session.add(
        OpportunitySignal(
            company_id=company_id,
            category="outdated_website",
            signal_code="audit_missing_https",
            title="Website not served over HTTPS",
            evidence_summary="Plain HTTP homepage detected.",
            source_url="http://alnoor-facilities.example",
            base_points=20.0,
            confidence=0.95,
            is_verified=True,
            is_mock=False,
        )
    )
    db_session.commit()
    RadarRepository(db_session).recalculate_scores(company_id=company_id)

    radar = api_client.get(f"/api/v1/radar/opportunities/{company_id}").json()
    assert radar["total_score"] >= 15

    # 4. Save public business contact manually with source URL
    contact_res = api_client.post(
        f"/api/v1/contacts/companies/{company_id}",
        json={
            "contact_type": "sales_email",
            "contact_value": "sales@alnoor-facilities.example",
            "source_url": "http://alnoor-facilities.example/contact",
            "verification_status": "domain_verified",
            "is_preferred": True,
        },
    )
    assert contact_res.status_code == 201

    # 5. Import company into CRM
    imp = api_client.post(
        "/api/v1/crm/leads/import",
        json={"company_ids": [company_id], "lead_source": "radar"},
    )
    assert imp.status_code == 200
    assert imp.json()["imported_count"] == 1
    lead_id = imp.json()["imported_lead_ids"][0]

    # 6. Generate outreach draft (deterministic fallback if Ollama offline), approve & record manual send
    draft_gen = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/drafts/generate",
        json={"template_key": "website_redesign", "save": True},
    )
    assert draft_gen.status_code == 200
    draft_id = draft_gen.json()["saved_draft"]["id"]

    api_client.patch(
        f"/api/v1/crm/drafts/{draft_id}",
        json={"consent_verified": True, "approval_status": "approved"},
    )
    sent = api_client.post(
        f"/api/v1/crm/drafts/{draft_id}/mark-sent",
        json={"confirm_manually_sent": True, "advance_status_to": "contacted"},
    )
    assert sent.status_code == 200

    # 7. Schedule follow-up
    due_at = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    fu = api_client.post(
        f"/api/v1/crm/leads/{lead_id}/follow-ups",
        json={"title": "Check reply from Al Noor", "due_at": due_at},
    )
    assert fu.status_code == 201

    # 8. AI analysis (use_ollama=False deterministic path — zero model dependency)
    ai = api_client.post(
        "/api/v1/ai/analyze-company",
        json={"company_id": company_id, "use_ollama": False},
    )
    assert ai.status_code == 200
    assert "Al Noor Facilities Dubai LLC" in ai.json()["response_text"]

    # 9. Simulate full restart: open a brand-new SQLAlchemy engine against the same SQLite file!
    db_session.close()
    fresh_engine: Engine = create_db_engine(test_db_url)
    try:
        fresh_factory = sessionmaker(bind=fresh_engine)
        with fresh_factory() as s:
            assert s.query(Company).count() == 1
            persisted = s.get(Company, company_id)
            assert persisted is not None
            assert persisted.crm_stage == "contacted"
    finally:
        fresh_engine.dispose()
