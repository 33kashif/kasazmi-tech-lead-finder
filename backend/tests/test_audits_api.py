"""Integration tests for Phase 5 Audit API, duplicate job prevention, Radar sync, and PDF export."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1 import audits as audits_api
from app.db.models import OpportunityScore, OpportunitySignal, WebsiteAudit
from app.db.repositories.audit_repo import AuditRepository
from app.services.auditing.engine import run_website_audit


def _sample_poor_audit_result(url: str) -> dict:
    return {
        "audited_url": url,
        "final_url": url,
        "audit_engine": "composite",
        "audit_status": "partial",
        "is_reachable": True,
        "http_status": 200,
        "redirect_count": 0,
        "response_time_ms": 420,
        "page_size_bytes": 14000,
        "resource_count": 6,
        "has_https": False,
        "ssl_valid": False,
        "mobile_friendly": False,
        "robots_allowed": True,
        "sitemap_found": False,
        "overall_health_score": 41,
        "mobile_score": 50,
        "performance_score": None,
        "seo_score": 45,
        "accessibility_score": 70,
        "best_practices_score": 42,
        "broken_links_count": 2,
        "detected_tech": ["WordPress"],
        "issues_json": [
            {
                "code": "missing_https",
                "category": "security",
                "severity": "high",
                "status": "confirmed_issue",
                "title": "Website is not served over HTTPS",
                "evidence": f"Plain HTTP response from {url}",
                "recommendation": "Enable HTTPS with a free TLS certificate.",
            },
            {
                "code": "missing_viewport",
                "category": "mobile",
                "severity": "high",
                "status": "confirmed_issue",
                "title": "Missing mobile viewport meta tag",
                "evidence": "No <meta name='viewport'> element found.",
                "recommendation": "Add responsive viewport tag.",
            },
            {
                "code": "broken_internal_links",
                "category": "technical",
                "severity": "medium",
                "status": "confirmed_issue",
                "title": "2 broken internal link(s) detected",
                "evidence": f"{url}/dead (404)",
                "recommendation": "Fix broken links.",
            },
        ],
        "security_json": {"has_https": False},
        "seo_json": {"title": "Test Site", "meta_description": None},
        "mobile_json": {"viewport_present": False},
        "performance_json": {"lighthouse_status": "not_completed", "lighthouse_performance_score": None},
        "recommendations_json": [{"priority": "high", "category": "security", "title": "Enable HTTPS", "action": "Install TLS"}],
        "checks_summary_json": [
            {"check": "availability", "status": "passed", "detail": "HTTP 200"},
            {"check": "lighthouse_performance", "status": "not_completed", "detail": "CLI unavailable"},
        ],
        "duration_ms": 480,
        "error_message": None,
    }


def test_start_audit_blocks_ssrf_urls_before_queuing(api_client: TestClient) -> None:
    company = api_client.post(
        "/api/v1/companies",
        json={"legal_name": "Safety Test Co", "country": "UAE", "city": "Dubai", "is_mock": False},
    ).json()

    resp_local = api_client.post(
        "/api/v1/audits",
        json={"company_id": company["id"], "website_url": "http://127.0.0.1/secret"},
    )
    assert resp_local.status_code == 400

    resp_meta = api_client.post(
        "/api/v1/audits",
        json={"company_id": company["id"], "website_url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert resp_meta.status_code == 400


def test_audit_lifecycle_duplicate_guard_history_radar_sync_and_pdf(
    api_client: TestClient,
    db_session: Session,
    test_engine,
    tmp_path: Path,
    monkeypatch,
) -> None:
    company = api_client.post(
        "/api/v1/companies",
        json={
            "legal_name": "Al Noor Audit Test Co",
            "industry": "Logistics companies",
            "country": "UAE",
            "city": "Dubai",
            "website_url": "http://alnoor-audit.example",
            "website_status": "active",
            "is_mock": False,
        },
    ).json()

    # Stub DNS validation inside API router so `.example` passes preflight without real network DNS.
    monkeypatch.setattr(
        audits_api,
        "validate_public_url",
        lambda url: type("T", (), {"url": url})(),
    )
    monkeypatch.setattr(
        audits_api,
        "run_website_audit",
        lambda url: _sample_poor_audit_result(url),
    )

    # Wire background task factory to the isolated temporary test database!
    test_factory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(audits_api, "get_session_factory", lambda: test_factory)

    # Prevent duplicate active audit while queued
    repo = AuditRepository(db_session)
    from app.db.models import Company

    db_comp = db_session.get(Company, company["id"])
    assert db_comp is not None
    queued = repo.create_queued_audit(db_comp, "http://alnoor-audit.example")

    dup_resp = api_client.post(
        "/api/v1/audits",
        json={"company_id": company["id"], "website_url": "http://alnoor-audit.example"},
    )
    assert dup_resp.status_code == 409

    # Finish first audit cleanly via background runner
    audits_api.execute_audit_background(queued.id, "http://alnoor-audit.example", session_factory=test_factory)

    # Second audit creates NEW historical snapshot (does NOT overwrite first!)
    run_2 = api_client.post(
        "/api/v1/audits",
        json={"company_id": company["id"], "website_url": "http://alnoor-audit.example"},
    )
    assert run_2.status_code == 202
    audit_2_id = run_2.json()["id"]
    assert audit_2_id != queued.id

    history = api_client.get(f"/api/v1/audits/company/{company['id']}/history").json()
    assert len(history["audits"]) == 2

    # Check Radar integration: confirmed audit issues produced capped verified signals WITHOUT duplicates!
    audit_sigs = list(
        db_session.scalars(
            select(OpportunitySignal).where(
                OpportunitySignal.company_id == company["id"],
                OpportunitySignal.signal_code.like("audit_%"),
            )
        ).all()
    )
    assert len(audit_sigs) == 3
    assert all(sig.is_verified is True for sig in audit_sigs)

    score_row = db_session.scalar(
        select(OpportunityScore).where(OpportunityScore.company_id == company["id"])
    )
    assert score_row is not None
    assert score_row.total_score == 25  # Capped cleanly at outdated_website max 25 pts!

    # Check audit filter endpoints
    crit_list = api_client.get("/api/v1/audits", params={"filter": "critical"}).json()
    assert crit_list["total"] >= 1
    assert crit_list["stats"]["critical"] >= 1

    # Check detail endpoint returns Radar impact & non-zero missing Lighthouse stays None
    detail = api_client.get(f"/api/v1/audits/{audit_2_id}").json()
    assert detail["performance_score"] is None
    assert detail["radar_score"] == 25
    assert len(detail["radar_signals_created"]) == 3

    # Check PDF generation returns a real valid PDF document
    pdf_path = repo.ensure_pdf_report(audit_2_id, output_dir=tmp_path)
    assert pdf_path is not None and pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF-")

    # Download via API endpoint
    pdf_resp = api_client.get(f"/api/v1/audits/{audit_2_id}/report")
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")

    # Ensure total WebsiteAudit rows == 2 (historical snapshots preserved)
    assert int(db_session.scalar(select(func.count()).select_from(WebsiteAudit)) or 0) == 2
