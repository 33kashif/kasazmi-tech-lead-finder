"""Phase 7 automated tests: public business contact extraction, privacy filters,
deduplication, caching, robots.txt, SSRF protection, provenance, manual-edit lock,
CRM prep, MOCK/REAL separation, and FastAPI endpoints (100% mocked transport)."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import OutboundRateLimiter
from app.db.models import (
    BusinessContact,
    Company,
    CompanySource,
    ContactSource,
    ContactVerification,
)
from app.db.repositories.company_repo import normalize_company_name
from app.db.repositories.contacts_repo import ContactsRepository
from app.services.contacts.enrichment import enrich_company_public_contacts
from app.services.contacts.extractor import (
    classify_business_email,
    discover_contact_and_about_pages,
    email_verification_status,
    extract_contacts_from_html,
    normalize_contact_value,
)

SAMPLE_HOMEPAGE_HTML = """
<!doctype html>
<html lang="en">
  <head>
    <title>Gulf Shield Security Services Dubai</title>
    <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": "Gulf Shield Security",
        "address": {
          "@type": "PostalAddress",
          "streetAddress": "Office 402, Business Bay Tower",
          "addressLocality": "Dubai",
          "addressCountry": "UAE"
        }
      }
    </script>
  </head>
  <body>
    <nav>
      <a href="/contact-us">Contact Us</a>
      <a href="/about">About Us</a>
      <a href="/login">Login</a>
      <a href="/brochure.pdf">Brochure</a>
      <a href="https://external-site.example.org/contact">External Contact</a>
    </nav>
    <main>
      <p>Email: <a href="mailto:info@gulfshield.ae">info@gulfshield.ae</a></p>
      <p>Sales: sales@gulfshield.ae</p>
      <p>Ignored personal gmail: ahmed.khan@gmail.com</p>
      <p>Ignored corporate personal: john.smith@gulfshield.ae</p>
      <p>Ignored system: noreply@gulfshield.ae</p>
      <p>Asset false positive: banner@2x.png</p>
      <p>Tel: <a href="tel:+97145550199">+971 4 555 0199</a></p>
      <p>Phone: 00000000</p>
      <p>Updated date: 2026-11-20</p>
      <a href="https://wa.me/971501234567">Chat on WhatsApp</a>
      <a href="https://www.linkedin.com/company/gulf-shield-security">LinkedIn Company</a>
      <a href="https://www.linkedin.com/in/john-doe-private">Personal LinkedIn</a>
      <a href="https://www.facebook.com/sharer/sharer.php?u=https://gulfshield.ae">Share</a>
      <a href="https://www.instagram.com/gulfshielddubai/">Instagram</a>
      <a href="https://www.instagram.com/p/ABC123/">IG Post</a>
    </main>
    <footer>
      <address>Suite 402, Business Bay Tower, Dubai, UAE</address>
    </footer>
  </body>
</html>
"""

SAMPLE_CONTACT_HTML = """
<!doctype html>
<html>
  <body>
    <h1>Contact Gulf Shield</h1>
    <p>Enquiries: <a href="mailto:enquiries@gulfshield.ae">enquiries@gulfshield.ae</a></p>
    <p>Info duplicate: INFO@gulfshield.ae</p>
    <p>Partner mailbox: quotes@partnergroup.ae</p>
    <p>Office: +971 4 555 0188</p>
    <p>WhatsApp Business: +971 50 123 4567</p>
  </body>
</html>
"""


def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def _make_company(
    db_session: Session,
    *,
    name: str,
    city: str = "Dubai",
    country: str = "UAE",
    industry: str = "Security",
    website_url: str | None = "https://gulfshield.ae",
    website_domain: str | None = "gulfshield.ae",
    email: str | None = None,
    phone: str | None = None,
    full_address: str | None = None,
    is_mock: bool = False,
    osm_url: str | None = None,
) -> Company:
    company = Company(
        legal_name=name,
        normalized_name=normalize_company_name(name),
        industry=industry,
        country=country,
        city=city,
        website_url=website_url,
        website_domain=website_domain,
        public_contact_email=email,
        public_phone=phone,
        full_address=full_address,
        is_mock=is_mock,
        discovered_at=datetime.now(timezone.utc),
    )
    db_session.add(company)
    db_session.flush()
    if osm_url:
        db_session.add(
            CompanySource(
                company_id=company.id,
                source_type="osm",
                source_name="OpenStreetMap Overpass",
                source_url=osm_url,
                is_mock=is_mock,
            )
        )
    db_session.commit()
    return company


def test_email_classification_and_personal_filtering() -> None:
    assert classify_business_email("info@gulfshield.ae") == "general_email"
    assert classify_business_email("SALES@gulfshield.ae") == "sales_email"
    assert classify_business_email("enquiries@gulfshield.ae") == "inquiry_email"
    assert classify_business_email("contact@gulfshield.ae") == "inquiry_email"
    assert classify_business_email("rfq@builder.ae") == "sales_email"
    # Role-based free webmail accepted as business role, still only format_valid.
    assert classify_business_email("sales.dubai@gmail.com") == "sales_email"
    status, conf = email_verification_status(
        "sales.dubai@gmail.com",
        website_domain="gulfshield.ae",
        source_type="official_website",
    )
    assert status == "format_valid"
    assert conf == "medium"
    # Domain match yields domain_verified (does not claim mailbox existence).
    status2, conf2 = email_verification_status(
        "sales@gulfshield.ae",
        website_domain="gulfshield.ae",
        source_type="official_website",
    )
    assert status2 == "domain_verified"
    assert conf2 == "high"
    # Strictly reject personal & system/asset emails.
    assert classify_business_email("ahmed.khan@gmail.com") is None
    assert classify_business_email("john.smith@gulfshield.ae") is None
    assert classify_business_email("noreply@gulfshield.ae") is None
    assert classify_business_email("icon@2x.png") is None


def test_html_extraction_and_page_discovery() -> None:
    pages = discover_contact_and_about_pages(
        SAMPLE_HOMEPAGE_HTML,
        "https://gulfshield.ae/",
        max_secondary_pages=2,
    )
    assert pages == [
        ("https://gulfshield.ae/contact-us", "contact_page"),
        ("https://gulfshield.ae/about", "about_page"),
    ]

    extracted = extract_contacts_from_html(
        SAMPLE_HOMEPAGE_HTML,
        page_url="https://gulfshield.ae/",
        source_type="official_website",
        website_domain="gulfshield.ae",
    )
    by_type_val = {(c.contact_type, c.normalized_value) for c in extracted}

    assert ("general_email", "info@gulfshield.ae") in by_type_val
    assert ("sales_email", "sales@gulfshield.ae") in by_type_val
    assert ("business_phone", "+97145550199") in by_type_val
    assert ("whatsapp_business", "+971501234567") in by_type_val
    assert ("social_link", "https://linkedin.com/company/gulf-shield-security") in by_type_val
    assert ("social_link", "https://instagram.com/gulfshielddubai") in by_type_val
    assert any(c.contact_type == "business_address" and "Business Bay" in c.contact_value for c in extracted)

    # Privacy & noise exclusions.
    all_vals = {c.normalized_value for c in extracted}
    assert "ahmed.khan@gmail.com" not in all_vals
    assert "john.smith@gulfshield.ae" not in all_vals
    assert "noreply@gulfshield.ae" not in all_vals
    assert "https://linkedin.com/in/john-doe-private" not in all_vals
    assert "https://facebook.com/sharer/sharer.php" not in all_vals
    assert "https://instagram.com/p/ABC123" not in all_vals
    assert "00000000" not in all_vals


def test_normalize_contact_value_dedup() -> None:
    assert normalize_contact_value("general_email", "  Info@Gulf.AE ") == "info@gulf.ae"
    assert normalize_contact_value("business_phone", "+971 (4) 555-0199") == "+97145550199"
    assert normalize_contact_value("whatsapp_business", "00971 50 123 4567") == "+971501234567"
    assert (
        normalize_contact_value("social_link", "https://www.linkedin.com/company/acme/?utm_source=x")
        == "https://linkedin.com/company/acme"
    )
    assert normalize_contact_value("business_address", "Suite 10,  Dubai,  UAE.") == "suite 10, dubai, uae"


def test_enrichment_uses_osm_cache_robots_and_preserves_manual_edits(db_session: Session) -> None:
    company = _make_company(
        db_session,
        name="Gulf Shield Security LLC",
        email="info@gulfshield.ae",
        phone="+971 4 555 0199",
        full_address="Office 402, Business Bay Tower, Dubai, UAE",
        osm_url="https://www.openstreetmap.org/node/123456",
    )

    request_counts = {"home": 0, "contact": 0, "robots": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/robots.txt":
            request_counts["robots"] += 1
            return httpx.Response(200, text="User-agent: *\nDisallow: /about\n")
        if path in {"", "/"}:
            request_counts["home"] += 1
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=SAMPLE_HOMEPAGE_HTML,
            )
        if path == "/contact-us":
            request_counts["contact"] += 1
            return httpx.Response(
                200,
                headers={"content-type": "text/html; charset=utf-8"},
                text=SAMPLE_CONTACT_HTML,
            )
        return httpx.Response(404, text="Not found")

    transport = httpx.MockTransport(handler)
    limiter = OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=50)
    repo = ContactsRepository(db_session)

    with httpx.Client(transport=transport) as client:
        res1 = enrich_company_public_contacts(
            db_session,
            company,
            use_cache=True,
            http_client=client,
            limiter=limiter,
            resolver=_public_resolver,
        )
        counts1 = repo.upsert_enrichment_result(company, res1)

    assert res1.osm_contacts_checked == 3
    assert counts1["created"] >= 8
    assert "https://gulfshield.ae/about" in res1.robots_blocked_urls
    assert request_counts["home"] == 1
    assert request_counts["contact"] == 1

    # Verify domain_verified vs format_valid vs website_verified statuses.
    contacts = list(
        db_session.scalars(select(BusinessContact).where(BusinessContact.company_id == company.id)).all()
    )
    by_val = {c.normalized_value: c for c in contacts}
    assert by_val["info@gulfshield.ae"].verification_status == "domain_verified"
    assert by_val["quotes@partnergroup.ae"].verification_status == "format_valid"
    assert by_val["https://gulfshield.ae/contact-us"].verification_status == "website_verified"
    assert by_val["+971501234567"].contact_type == "whatsapp_business"

    # Manually edit info@gulfshield.ae to outdated + note -> re-enrichment must NOT overwrite it!
    edited = repo.update_contact(
        by_val["info@gulfshield.ae"],
        verification_status="outdated",
        notes="Bounced during manual check",
        verification_note="Confirmed bounce manually",
    )
    assert edited.is_manually_edited is True

    # Run second enrichment with cache enabled -> zero extra HTTP calls for home/contact!
    with httpx.Client(transport=transport) as client:
        res2 = enrich_company_public_contacts(
            db_session,
            company,
            use_cache=True,
            http_client=client,
            limiter=limiter,
            resolver=_public_resolver,
        )
        counts2 = repo.upsert_enrichment_result(company, res2)

    assert request_counts["home"] == 1
    assert request_counts["contact"] == 1
    assert len(res2.pages_from_cache) >= 2
    assert counts2["skipped_manual"] >= 1

    reloaded = db_session.get(BusinessContact, edited.id)
    assert reloaded is not None
    assert reloaded.verification_status == "outdated"
    assert reloaded.notes == "Bounced during manual check"

    # Verify CompanySource / ContactSource provenance and ContactVerification history persisted.
    sources = list(db_session.scalars(select(ContactSource).where(ContactSource.contact_id == edited.id)).all())
    assert len(sources) >= 2  # both OSM and official_website linked!
    ver_events = list(
        db_session.scalars(
            select(ContactVerification).where(ContactVerification.contact_id == edited.id)
        ).all()
    )
    assert any(ev.new_status == "outdated" and ev.method == "manual_review" for ev in ver_events)


def test_enrichment_handles_ssrf_missing_website_and_mock_safely(db_session: Session) -> None:
    ssrf_company = _make_company(
        db_session,
        name="Internal Attempt Co",
        website_url="http://127.0.0.1:8080/admin",
        website_domain="127.0.0.1",
    )
    res_ssrf = enrich_company_public_contacts(db_session, ssrf_company)
    assert not res_ssrf.pages_visited
    assert any("Blocked unsafe URL" in w for w in res_ssrf.warnings)

    no_web = _make_company(
        db_session,
        name="No Website Cleaning LLC",
        website_url=None,
        website_domain=None,
        phone="+971 4 333 2222",
        osm_url="https://www.openstreetmap.org/node/999",
    )
    res_no_web = enrich_company_public_contacts(db_session, no_web)
    assert res_no_web.osm_contacts_checked == 1
    assert res_no_web.skipped_reason is not None

    mock_co = _make_company(
        db_session,
        name="Mock Horizon Tech",
        website_url="https://mock-horizon.example",
        website_domain="mock-horizon.example",
        is_mock=True,
    )
    res_mock = enrich_company_public_contacts(db_session, mock_co)
    assert not res_mock.pages_visited
    assert "MOCK" in (res_mock.skipped_reason or "")


def test_api_endpoints_filters_crm_prep_and_mock_separation(
    api_client: TestClient,
    db_session: Session,
) -> None:
    real_co = _make_company(
        db_session,
        name="Emirates Clean Pro",
        city="Dubai",
        country="UAE",
        industry="Cleaning",
        website_url="https://emiratesclean.ae",
        website_domain="emiratesclean.ae",
        is_mock=False,
    )
    mock_co = _make_company(
        db_session,
        name="Mock Alpha Logistics",
        city="London",
        country="UK",
        industry="Logistics",
        website_url=None,
        website_domain=None,
        is_mock=True,
    )

    # Manual add contact (valid)
    add_res = api_client.post(
        f"/api/v1/contacts/companies/{real_co.id}",
        json={
            "contact_type": "sales_email",
            "contact_value": "sales@emiratesclean.ae",
            "source_url": "https://emiratesclean.ae/contact",
            "verification_status": "domain_verified",
            "confidence_level": "high",
            "is_preferred": True,
            "notes": "Main sales desk",
        },
    )
    assert add_res.status_code == 201
    contact_id = add_res.json()["id"]

    # Duplicate manual add returns 409
    dup_res = api_client.post(
        f"/api/v1/contacts/companies/{real_co.id}",
        json={
            "contact_type": "sales_email",
            "contact_value": "SALES@emiratesclean.ae",
            "source_url": "https://emiratesclean.ae/about",
        },
    )
    assert dup_res.status_code == 409

    # Invalid email returns 422
    bad_res = api_client.post(
        f"/api/v1/contacts/companies/{real_co.id}",
        json={
            "contact_type": "general_email",
            "contact_value": "not-an-email",
            "source_url": "https://emiratesclean.ae",
        },
    )
    assert bad_res.status_code == 422

    # Invalid source URL returns 422
    bad_url = api_client.post(
        f"/api/v1/contacts/companies/{real_co.id}",
        json={
            "contact_type": "general_email",
            "contact_value": "info@emiratesclean.ae",
            "source_url": "javascript:alert(1)",
        },
    )
    assert bad_url.status_code == 422

    # Directory filtering & MOCK/REAL separation
    real_only = api_client.get("/api/v1/contacts?data_type=real&email_available=true&city=Dubai")
    assert real_only.status_code == 200
    body_real = real_only.json()
    assert body_real["total"] == 1
    assert body_real["items"][0]["company_name"] == "Emirates Clean Pro"
    assert body_real["items"][0]["primary_email"] == "sales@emiratesclean.ae"
    assert "does NOT confirm mailbox existence" in body_real["verification_notice"]

    mock_only = api_client.get("/api/v1/contacts?data_type=mock&website_available=false")
    assert mock_only.status_code == 200
    assert mock_only.json()["total"] == 1
    assert mock_only.json()["items"][0]["company_id"] == mock_co.id

    # Update verification status & notes
    patch_res = api_client.patch(
        f"/api/v1/contacts/{contact_id}",
        json={"verification_status": "outdated", "verification_note": "Changed on site"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["verification_status"] == "outdated"

    # Single contact detail
    detail_res = api_client.get(f"/api/v1/contacts/{contact_id}")
    assert detail_res.status_code == 200
    assert len(detail_res.json()["verifications"]) == 2

    # CRM prep update
    crm_res = api_client.patch(
        f"/api/v1/contacts/companies/{real_co.id}/crm-prep",
        json={
            "preferred_contact_channel": "email",
            "contacted": True,
            "saved_to_crm": True,
            "notes": "Call after 10 AM GST",
        },
    )
    assert crm_res.status_code == 200
    crm_body = crm_res.json()
    assert crm_body["preferred_contact_channel"] == "email"
    assert crm_body["contacted_at"] is not None
    assert crm_body["saved_to_crm"] is True
    assert crm_body["notes"] == "Call after 10 AM GST"

    # History endpoint
    hist_res = api_client.get(f"/api/v1/contacts/companies/{real_co.id}/history")
    assert hist_res.status_code == 200
    assert len(hist_res.json()["verification_events"]) == 2

    # 404 checks
    assert api_client.get("/api/v1/contacts/missing-id").status_code == 404
    assert api_client.get("/api/v1/contacts/companies/missing-id").status_code == 404

    # Cascade delete check
    db_session.delete(real_co)
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(BusinessContact, contact_id) is None
