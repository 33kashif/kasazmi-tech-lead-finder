"""Tests for Real-World Customer Discovery additions: Fit Score (7 buckets),
Tavily optional provider, OSM business-name search sanitization, Provider Status API,
REAL/MOCK/TEST data_status, and CSV export formula-injection protection."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import httpx
from sqlalchemy.orm import Session

from app.core.rate_limit import OutboundRateLimiter
from app.db.models import Company
from app.services.connectors.osm_overpass import build_overpass_query
from app.services.connectors.tavily_search import TavilyServiceError, search_tavily_businesses
from app.services.radar.fit_score import compute_opportunity_fit_score


def test_fit_score_exact_seven_buckets_and_cap_100() -> None:
    now = datetime.now(timezone.utc)
    full = compute_opportunity_fit_score(
        website_url=None,
        website_status="none_found",
        checked_source_count=2,
        confirmed_audit_issues=["Missing HTTPS", "No viewport", "Broken link"],
        audit_health_score=40,
        audit_source_url="https://example.ae",
        has_https=False,
        mobile_friendly=False,
        incorporated_date=(now - timedelta(days=90)).date(),
        verified_new_signal=True,
        verified_hiring_or_expansion_signals=["Web Developer", "New Branch"],
        hiring_source_urls=["https://jobs.example.org/1"],
        industry="Security companies",
        has_public_email=True,
        has_public_phone=True,
        contact_source_urls=["https://osm.example.org/1"],
        last_evidence_at=now,
        all_source_urls=["https://osm.example.org/1", "https://search.example.org/2"],
        now=now,
    )
    assert full.total_score == 100
    assert full.priority_label == "High Priority"
    assert "NOT a guaranteed probability" in full.disclaimer
    by_key = {b.key: b for b in full.buckets}
    assert by_key["no_website"].points == 25
    assert by_key["website_problems"].points == 20
    assert by_key["new_business"].points == 15
    assert by_key["hiring_expansion"].points == 15
    assert by_key["industry_relevance"].points == 10
    assert by_key["public_contact"].points == 5
    assert by_key["evidence_freshness"].points == 10

    # Single-source missing website must NOT claim full 25 pts.
    single = compute_opportunity_fit_score(
        website_url=None,
        website_status="none_found",
        checked_source_count=1,
        confirmed_audit_issues=[],
        audit_health_score=None,
        audit_source_url=None,
        has_https=None,
        mobile_friendly=None,
        incorporated_date=None,
        verified_new_signal=False,
        verified_hiring_or_expansion_signals=[],
        hiring_source_urls=[],
        industry="Logistics",
        has_public_email=False,
        has_public_phone=False,
        contact_source_urls=[],
        last_evidence_at=now,
        all_source_urls=["https://www.openstreetmap.org/node/1"],
        now=now,
    )
    s_by_key = {b.key: b for b in single.buckets}
    assert s_by_key["no_website"].points == 12
    assert "verify before assuming" in s_by_key["no_website"].evidence


def test_overpass_business_name_search_is_sanitized() -> None:
    q = build_overpass_query(
        latitude=25.1865,
        longitude=55.2644,
        radius_km=3.0,
        industries=["security"],
        business_name='Al Noor"; out body; /*',
    )
    assert '";' not in q
    assert "/*" not in q
    assert 'nwr["name"~"Al Noor out body",i]' in q


def test_tavily_unconfigured_errors_honestly_and_mocked_tavily_parses_results(
    db_session: Session,
    monkeypatch,
) -> None:
    from app.core import config as cfg_mod

    monkeypatch.setenv("TAVILY_API_KEY", "")
    cfg_mod.get_settings.cache_clear()
    try:
        try:
            search_tavily_businesses(db_session, query="Security Dubai", industry="Security companies")
        except TavilyServiceError as exc:
            assert exc.status_code == 503
            assert "TAVILY_API_KEY" in str(exc)
        else:
            raise AssertionError("Expected TavilyServiceError when key is missing")

        # Now provide a synthetic test key with mocked HTTP transport.
        monkeypatch.setenv("TAVILY_API_KEY", "tvly-test-not-a-real-key")
        cfg_mod.get_settings.cache_clear()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Gulf Guard Security Services - Dubai UAE",
                            "url": "https://gulfguard.ae/about",
                            "content": "Licensed security guarding firm in Business Bay, Dubai.",
                        },
                        {
                            "title": "YellowPages Dubai Listing",
                            "url": "https://www.yellowpages.ae/gulfguard",
                            "content": "Directory page",
                        },
                    ]
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            results, from_cache, status_code = search_tavily_businesses(
                db_session,
                query="Security Dubai",
                industry="Security companies",
                http_client=client,
                limiter=OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=10),
            )
        assert status_code == 200
        assert from_cache is False
        assert len(results) == 2
        assert results[0].company_name == "Gulf Guard Security Services"
        assert results[0].website_url == "https://gulfguard.ae"
        # Directory URL must NOT be mistaken for an official company website!
        assert results[1].website_url is None
    finally:
        monkeypatch.delenv("TAVILY_API_KEY", raising=False)
        cfg_mod.get_settings.cache_clear()


def test_providers_status_fit_score_endpoint_and_csv_formula_guard(
    api_client: TestClient,
    db_session: Session,
) -> None:
    st_res = api_client.get("/api/v1/providers/status")
    assert st_res.status_code == 200
    keys = {p["provider_key"] for p in st_res.json()}
    assert {"osm_overpass", "tavily_search", "website_auditor", "public_job_feeds", "contact_extractor", "ollama_local"}.issubset(keys)
    # Never expose key values!
    assert "tvly-" not in st_res.text

    probe = api_client.post("/api/v1/providers/tavily_search/probe")
    assert probe.status_code == 200
    assert probe.json()["connected"] is False

    # Create a REAL company + CRM lead with a formula-like name to verify CSV escaping.
    co = Company(
        legal_name="=CMD('calc') Clean Co",
        normalized_name="cmd calc clean co",
        industry="Cleaning companies",
        country="UAE",
        city="Dubai",
        is_mock=False,
        data_status="REAL",
    )
    db_session.add(co)
    db_session.commit()

    fit_res = api_client.get(f"/api/v1/discovery/fit-score/{co.id}")
    assert fit_res.status_code == 200
    assert fit_res.json()["total_score"] >= 10

    api_client.post("/api/v1/crm/leads/import", json={"company_ids": [co.id]})
    csv_res = api_client.get("/api/v1/crm/leads/export?format=csv&data_type=real")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    # Leading '=' MUST be escaped with single quote to block Excel/Sheets formula execution!
    assert "'=CMD" in csv_res.text
