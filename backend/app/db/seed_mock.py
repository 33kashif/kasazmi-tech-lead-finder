"""Idempotent seed of 18 clearly labeled fictional MOCK companies for Phase 3 testing.

IMPORTANT:
- Every record is strictly fictional and flagged `is_mock = True`.
- All URLs use RFC 2606 reserved `.example` domains so no real business is misrepresented.
- Runnable via CLI: `python -m app.db.seed_mock`
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.init_db import init_db
from app.db.models import (
    AuditLog,
    Company,
    CompanySource,
    OpportunityScore,
    OpportunitySignal,
    ScanJob,
    WebsiteAudit,
)
from app.db.repositories.company_repo import extract_domain, normalize_company_name
from app.db.session import get_session_factory
from app.services.radar.scoring import SignalInput, calculate_opportunity_score

logger = logging.getLogger(__name__)

MOCK_ATTRIBUTION = "MOCK TEST DATA — Fictional company created for Phase 3 Opportunity Radar testing only."


def _days_ago(reference: datetime, days: int) -> datetime:
    return reference - timedelta(days=days)


def _days_from_now(reference: datetime, days: int) -> datetime:
    return reference + timedelta(days=days)


def _build_mock_catalog(ref: datetime) -> list[dict[str, Any]]:
    """Return 18 fictional companies spanning Hot, Warm, Watch, edge cases, and 1 duplicate pair."""
    today = ref.date()

    return [
        # --- HOT (80-100) ---
        {
            "legal_name": "Harborlight Dental Studio",
            "industry": "Healthcare",
            "country": "India",
            "city": "Bengaluru",
            "full_address": "104 Mock Avenue, Indiranagar, Bengaluru (Fictional)",
            "latitude": 12.9784,
            "longitude": 77.6408,
            "website_url": "https://harborlight-dental.example",
            "website_status": "broken",
            "incorporated_date": today - timedelta(days=45),
            "public_phone": "+91 80 5550 1001",
            "audit": {
                "performance_score": 34,
                "seo_score": 52,
                "accessibility_score": 61,
                "best_practices_score": 58,
                "has_https": True,
                "ssl_valid": False,
                "mobile_friendly": False,
                "broken_links_count": 4,
                "detected_tech": ["legacy-cms", "jquery-1.12"],
                "issues_json": [
                    {"code": "expired_ssl", "severity": "high", "label": "SSL certificate invalid/expired"},
                    {"code": "poor_mobile", "severity": "high", "label": "Not mobile-friendly"},
                    {"code": "slow_lcp", "severity": "high", "label": "Performance score 34/100"},
                ],
            },
            "signals": [
                ("hiring_dev", "public_web_dev_job", "Hiring React/Next.js web developer", "Public demo listing seeking a frontend developer for booking portal.", 30, 1.0, 2, 28),
                ("outdated_website", "expired_ssl_slow_mobile", "Invalid SSL and slow mobile site", "Mock audit found invalid SSL, 34/100 performance, and 4 broken links.", 25, 1.0, 4, None),
                ("no_website", "missing_booking_portal", "No dedicated online booking site", "Mock check found main site broken with no working appointment portal.", 15, 0.80, 4, None),
                ("newly_established", "registered_under_90d", "Incorporated 45 days ago", "Fictional mock registry filing shows registration within last 90 days.", 15, 0.98, 10, None),
                ("growth_signal", "new_branch_announcement", "Opening second mock clinic wing", "Fictional press release announcing expanded patient capacity.", 15, 0.95, 6, 60),
            ],
        },
        {
            "legal_name": "Kestrel Cold-Chain Logistics",
            "industry": "Logistics",
            "country": "UK",
            "city": "Manchester",
            "full_address": "18 Sample Wharf Road, Manchester (Fictional)",
            "latitude": 53.4808,
            "longitude": -2.2426,
            "website_url": "https://kestrel-coldchain.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=210),
            "public_phone": "+44 161 555 0102",
            "audit": {
                "performance_score": 41,
                "seo_score": 49,
                "accessibility_score": 66,
                "best_practices_score": 62,
                "has_https": False,
                "ssl_valid": False,
                "mobile_friendly": False,
                "broken_links_count": 3,
                "detected_tech": ["php-legacy", "bootstrap-3"],
                "issues_json": [
                    {"code": "no_https", "severity": "high", "label": "Serving traffic over plain HTTP"},
                    {"code": "legacy_framework", "severity": "medium", "label": "Outdated Bootstrap 3 layout"},
                ],
            },
            "signals": [
                ("hiring_dev", "website_redesign_rfp", "Public RFP for logistics portal rebuild", "Fictional project brief requesting customer tracking dashboard rebuild.", 30, 0.98, 4, 25),
                ("outdated_website", "no_https_legacy_stack", "No HTTPS & legacy Bootstrap 3 site", "Mock check detected HTTP-only site with 41/100 performance.", 25, 1.0, 3, None),
                ("growth_signal", "fleet_expansion", "Added 12 refrigerated mock vans", "Fictional expansion update citing regional warehouse launch.", 15, 0.95, 8, 90),
                ("newly_established", "registered_under_1y", "Registered 7 months ago", "Fictional filing date within last 12 months.", 15, 0.96, 10, None),
            ],
        },
        {
            "legal_name": "Suncrest Realty Partners",
            "industry": "Real Estate",
            "country": "UAE",
            "city": "Dubai",
            "full_address": "Tower 9 Demo Bay, Business Bay, Dubai (Fictional)",
            "latitude": 25.1850,
            "longitude": 55.2650,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=30),
            "public_phone": "+971 4 555 0103",
            "signals": [
                ("hiring_dev", "frontend_contractor_post", "Seeking freelance web developer", "Fictional public post asking for property listing site developer.", 30, 1.0, 3, 30),
                ("no_website", "listing_missing_website", "No official website found", "Mock listing exists with no official website URL detected.", 25, 1.0, 5, None),
                ("newly_established", "registered_under_90d", "Founded 30 days ago", "Fictional incorporation record within last 90 days.", 15, 1.0, 7, None),
                ("growth_signal", "team_hiring_surge", "Hiring 4 sales advisors", "Fictional announcement describing rapid launch hiring.", 15, 0.96, 4, 45),
            ],
        },
        {
            "legal_name": "Bramble & Co. Interiors",
            "industry": "Home Services",
            "country": "USA",
            "city": "Austin",
            "full_address": "720 Fiction Blvd, Austin (Fictional)",
            "latitude": 30.2672,
            "longitude": -97.7431,
            "website_url": "https://bramble-interiors.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=65),
            "public_phone": "+1 512 555 0104",
            "audit": {
                "performance_score": 46,
                "seo_score": 44,
                "accessibility_score": 59,
                "best_practices_score": 68,
                "has_https": True,
                "ssl_valid": True,
                "mobile_friendly": False,
                "broken_links_count": 2,
                "detected_tech": ["old-wordpress-theme"],
                "issues_json": [
                    {"code": "missing_meta", "severity": "medium", "label": "Missing meta descriptions & OpenGraph tags"},
                    {"code": "poor_mobile", "severity": "high", "label": "Horizontal scroll on mobile viewport"},
                ],
            },
            "signals": [
                ("hiring_dev", "wordpress_dev_needed", "Hiring web developer for portfolio site", "Fictional public job board post seeking custom theme overhaul.", 30, 0.98, 5, 30),
                ("outdated_website", "slow_mobile_seo", "Poor mobile layout & SEO score 44", "Mock audit flagged missing meta tags and slow hero images.", 25, 0.98, 6, None),
                ("newly_established", "registered_under_90d", "Established 65 days ago", "Fictional registration under 90 days old.", 15, 0.98, 12, None),
                ("growth_signal", "showroom_opening", "Opening flagship mock showroom", "Fictional announcement for downtown showroom opening.", 15, 0.96, 10, 60),
            ],
        },
        {
            "legal_name": "CivicSpark EdTech Labs",
            "industry": "Education",
            "country": "India",
            "city": "Pune",
            "full_address": "55 Mock Plaza, Baner, Pune (Fictional)",
            "latitude": 18.5590,
            "longitude": 73.7868,
            "website_url": "https://civicspark-edtech.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=80),
            "public_phone": "+91 20 5550 1005",
            "audit": {
                "performance_score": 48,
                "seo_score": 55,
                "accessibility_score": 60,
                "best_practices_score": 70,
                "has_https": True,
                "ssl_valid": True,
                "mobile_friendly": True,
                "broken_links_count": 5,
                "detected_tech": ["react-spa-unoptimized"],
                "issues_json": [
                    {"code": "broken_links", "severity": "high", "label": "5 broken course enrollment links"},
                ],
            },
            "signals": [
                ("hiring_dev", "fullstack_dev_post", "Hiring fullstack FastAPI/React engineer", "Fictional remote feed post for web platform builder.", 30, 1.0, 1, 30),
                ("outdated_website", "broken_enrollment_links", "5 broken enrollment links detected", "Mock audit flagged broken links on pricing and signup pages.", 25, 0.96, 5, None),
                ("newly_established", "registered_under_90d", "Launched 80 days ago", "Fictional incorporation record within last 90 days.", 15, 0.98, 8, None),
                ("growth_signal", "cohort_expansion", "Expanding to 3 new demo cities", "Fictional press release announcing new student cohorts.", 15, 0.96, 3, 60),
            ],
        },
        # --- WARM (55-79) ---
        {
            "legal_name": "Meadowlark Bakery & Roasters",
            "industry": "Hospitality",
            "country": "USA",
            "city": "Austin",
            "full_address": "89 Sample Street, East Austin (Fictional)",
            "latitude": 30.2620,
            "longitude": -97.7210,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=50),
            "public_phone": "+1 512 555 0106",
            "signals": [
                ("no_website", "listing_missing_website", "No official website found", "Mock neighborhood listing has phone and hours but no website.", 25, 0.94, 8, None),
                ("newly_established", "registered_under_90d", "Opened 50 days ago", "Fictional recent launch announcement.", 15, 0.90, 12, None),
                ("growth_signal", "weekend_catering_launch", "Launching corporate catering", "Fictional announcement inviting bulk office orders.", 14, 0.85, 11, 45),
                ("hiring_dev", "simple_site_request", "Asking for online menu developer", "Fictional public community post looking for a menu website.", 18, 0.78, 12, 30),
            ],
        },
        {
            "legal_name": "Northbridge Physio Care",
            "industry": "Healthcare",
            "country": "Canada",
            "city": "Toronto",
            "full_address": "412 Mockside Ave, Toronto (Fictional)",
            "latitude": 43.6532,
            "longitude": -79.3832,
            "website_url": "https://northbridge-physio.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=400),
            "public_phone": "+1 416 555 0107",
            "audit": {
                "performance_score": 39,
                "seo_score": 50,
                "accessibility_score": 54,
                "best_practices_score": 60,
                "has_https": True,
                "ssl_valid": True,
                "mobile_friendly": False,
                "broken_links_count": 1,
                "detected_tech": ["legacy-builder"],
                "issues_json": [
                    {"code": "accessibility", "severity": "medium", "label": "Low contrast and missing form labels"},
                ],
            },
            "signals": [
                ("hiring_dev", "web_maintenance_dev", "Hiring part-time web developer", "Fictional job feed listing for appointment site updates.", 28, 0.95, 6, 30),
                ("outdated_website", "slow_non_mobile", "Performance 39 & not mobile-friendly", "Mock audit noted slow load times and outdated layout.", 25, 0.96, 14, None),
                ("growth_signal", "new_therapist_team", "Added 3 specialists", "Fictional team expansion post on demo news feed.", 14, 0.90, 12, 60),
            ],
        },
        {
            "legal_name": "Saffron Leaf Spice Co.",
            "industry": "Retail",
            "country": "India",
            "city": "Jaipur",
            "full_address": "14 Sample Bazaar, Jaipur (Fictional)",
            "latitude": 26.9124,
            "longitude": 75.7873,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=120),
            "public_phone": "+91 141 5550 108",
            "signals": [
                ("no_website", "no_ecommerce_site", "No official website found", "Mock retail business sells via phone/walk-in; no domain found.", 25, 0.95, 10, None),
                ("growth_signal", "wholesale_expansion", "Expanding wholesale distribution", "Fictional trade notice announcing export packaging.", 15, 0.90, 7, 60),
                ("newly_established", "registered_under_6m", "Registered 4 months ago", "Fictional filing date 120 days ago.", 15, 0.92, 15, None),
                ("hiring_dev", "ecommerce_inquiry", "Public post seeking Shopify/web help", "Fictional announcement exploring online storefront setup.", 18, 0.80, 15, 30),
            ],
        },
        {
            "legal_name": "Alderwood Legal Advisory",
            "industry": "Legal Services",
            "country": "UK",
            "city": "London",
            "full_address": "77 Placeholder Lane, London (Fictional)",
            "latitude": 51.5074,
            "longitude": -0.1278,
            "website_url": "https://alderwood-legal.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=600),
            "public_phone": "+44 20 7946 0109",
            "audit": {
                "performance_score": 44,
                "seo_score": 48,
                "accessibility_score": 57,
                "best_practices_score": 55,
                "has_https": False,
                "ssl_valid": False,
                "mobile_friendly": False,
                "broken_links_count": 2,
                "detected_tech": ["static-html-2016"],
                "issues_json": [
                    {"code": "no_https", "severity": "high", "label": "Missing HTTPS redirect"},
                ],
            },
            "signals": [
                ("outdated_website", "missing_https_old_html", "Outdated static site without HTTPS", "Mock audit found HTTP-only HTML site from older layout era.", 25, 0.98, 8, None),
                ("hiring_dev", "agency_web_refresh", "Seeking web developer for redesign", "Fictional brief seeking accessible corporate redesign.", 28, 0.95, 6, 30),
                ("growth_signal", "new_practice_area", "Launched IP advisory practice", "Fictional press notice announcing expanded partner team.", 14, 0.90, 12, 60),
            ],
        },
        {
            "legal_name": "Copperline Fitness Collective",
            "industry": "Fitness",
            "country": "Canada",
            "city": "Toronto",
            "full_address": "203 Demo King West, Toronto (Fictional)",
            "latitude": 43.6448,
            "longitude": -79.4021,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=70),
            "public_phone": "+1 416 555 0110",
            "signals": [
                ("no_website", "missing_booking_site", "No official website found", "Mock studio record has no website or booking link found.", 25, 0.94, 15, None),
                ("newly_established", "new_studio_launch", "Opened 70 days ago", "Fictional recent launch inside 90-day window.", 15, 0.94, 20, None),
                ("growth_signal", "membership_waitlist", "Published class waitlist expansion", "Fictional update adding evening strength classes.", 15, 0.85, 10, 45),
                ("hiring_dev", "booking_app_contractor", "Looking for web booking freelancer", "Fictional post requesting online schedule page.", 18, 0.78, 16, 30),
            ],
        },
        # --- DUPLICATE PAIR (intentional for Phase 3 Duplicate Detection demonstration) ---
        {
            "legal_name": "Riverbend Solar Tech Pvt Ltd",
            "industry": "Energy & Cleantech",
            "country": "India",
            "city": "Pune",
            "full_address": "Plot 12 Mock Park, Hinjewadi, Pune (Fictional)",
            "latitude": 18.5913,
            "longitude": 73.7389,
            "website_url": "https://riverbendsolar.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=150),
            "public_phone": "+91 20 5550 8899",
            "registry_number": "MOCK-REG-4041",
            "signals": [
                ("hiring_dev", "frontend_role", "Hiring frontend developer", "Fictional job feed listing for solar savings calculator UI.", 28, 0.95, 5, 30),
                ("outdated_website", "slow_dashboard_page", "Slow homepage & unoptimized assets", "Mock audit noted 49/100 performance on mobile.", 24, 0.95, 12, None),
                ("growth_signal", "regional_installer_deals", "Signed 2 mock housing partners", "Fictional update announcing residential installations.", 15, 0.92, 10, 60),
            ],
        },
        {
            "legal_name": "Riverbend Solar Tech",
            "industry": "Energy & Cleantech",
            "country": "India",
            "city": "Pune",
            "full_address": "12 Mock Park Phase 1, Hinjewadi, Pune (Fictional)",
            "latitude": 18.5916,
            "longitude": 73.7392,
            "website_url": "https://www.riverbendsolar.example/home",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=150),
            "public_phone": "020-5550-8899",
            "notes": "Intentional MOCK near-duplicate entry used to demonstrate Phase 3 Duplicate Detection.",
            "signals": [
                ("outdated_website", "slow_mobile_check", "Mobile speed warning", "Mock duplicate entry mirroring slow mobile asset clue.", 20, 0.85, 25, None),
                ("growth_signal", "mock_press_note", "Mentioned in mock clean-energy roundup", "Fictional announcement referencing regional expansion.", 12, 0.78, 30, 90),
            ],
        },
        # --- WATCH (0-54) INCLUDING EDGE CASES (old signals, expired signal, missing website only) ---
        {
            "legal_name": "Pinecrest Veterinary Clinic",
            "industry": "Healthcare",
            "country": "USA",
            "city": "Austin",
            "full_address": "301 Fiction Oak Dr, Austin (Fictional)",
            "latitude": 30.3072,
            "longitude": -97.7560,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=800),
            "public_phone": "+1 512 555 0113",
            "signals": [
                ("no_website", "listing_missing_website", "No official website found", "Older mock directory record without a listed website.", 25, 0.85, 75, None),
                ("newly_established", "older_company", "Established over 2 years ago", "Older fictional registration showing heavy freshness decay.", 10, 0.80, 420, None),
            ],
        },
        {
            "legal_name": "CloudLoom Analytics",
            "industry": "SaaS / Tech",
            "country": "UK",
            "city": "London",
            "full_address": "9 Sample Tech Hub, Shoreditch, London (Fictional)",
            "latitude": 51.5246,
            "longitude": -0.0780,
            "website_url": "https://cloudloom-analytics.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=520),
            "public_phone": "+44 20 7946 0114",
            "audit": {
                "performance_score": 88,
                "seo_score": 91,
                "accessibility_score": 92,
                "best_practices_score": 94,
                "has_https": True,
                "ssl_valid": True,
                "mobile_friendly": True,
                "broken_links_count": 0,
                "detected_tech": ["react", "vite", "tailwind"],
                "issues_json": [],
            },
            "signals": [
                ("growth_signal", "feature_release", "Published minor mock product update", "Fictional changelog post noting new CSV export.", 12, 0.78, 40, 90),
                # Expired job post edge case: must contribute 0 points!
                ("hiring_dev", "expired_frontend_role", "Expired frontend role (edge case)", "Fictional older listing past its expiry date — contributes 0 pts.", 30, 1.0, 95, -15),
            ],
        },
        {
            "legal_name": "Lantern Cove Boutique Hotel",
            "industry": "Hospitality",
            "country": "UAE",
            "city": "Dubai",
            "full_address": "Corniche Sample Way, Dubai (Fictional)",
            "latitude": 25.2048,
            "longitude": 55.2708,
            "website_url": "https://lantern-cove.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=900),
            "public_phone": "+971 4 555 0115",
            "signals": [
                ("outdated_website", "old_audit_snapshot", "Older performance warning (140d ago)", "Mock older audit showing freshness decay over time.", 24, 0.80, 140, None),
                ("growth_signal", "seasonal_promo", "Old seasonal event notice (160d ago)", "Older fictional promo signal heavily decayed by age.", 15, 0.75, 160, None),
            ],
        },
        {
            "legal_name": "Bluebell Tutoring Center",
            "industry": "Education",
            "country": "India",
            "city": "Bengaluru",
            "full_address": "42 Mock Layout, Jayanagar, Bengaluru (Fictional)",
            "latitude": 12.9250,
            "longitude": 77.5938,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=200),
            "public_phone": "+91 80 5550 1116",
            "signals": [
                ("no_website", "missing_site_low_conf", "No website found (low confidence)", "Mock partial directory entry pending manual check.", 22, 0.55, 25, None),
                ("newly_established", "registered_under_1y", "Opened ~6.5 months ago", "Fictional founding date within 1 year.", 15, 0.85, 130, None),
            ],
        },
        {
            "legal_name": "Granite Peak Freight",
            "industry": "Logistics",
            "country": "Canada",
            "city": "Toronto",
            "full_address": "880 Demo Industrial Rd, Toronto (Fictional)",
            "latitude": 43.7001,
            "longitude": -79.4163,
            "website_url": "https://granite-peak-freight.example",
            "website_status": "active",
            "incorporated_date": today - timedelta(days=1100),
            "public_phone": "+1 416 555 0117",
            "signals": [
                ("outdated_website", "minor_seo_gap", "Minor SEO metadata warning", "Mock check found missing alt attributes on 3 images.", 14, 0.80, 65, None),
            ],
        },
        {
            "legal_name": "Oakridge Home Repairs",
            "industry": "Home Services",
            "country": "UK",
            "city": "Manchester",
            "full_address": "5 Fictional Terrace, Salford, Manchester (Fictional)",
            "latitude": 53.4875,
            "longitude": -2.2901,
            "website_url": None,
            "website_status": "none_found",
            "incorporated_date": today - timedelta(days=100),
            "public_phone": "+44 161 555 0118",
            "signals": [
                ("no_website", "listing_missing_website", "No official website found", "Mock neighborhood entry with phone only.", 25, 0.90, 20, None),
                ("newly_established", "registered_under_6m", "Founded ~3 months ago", "Fictional launch date roughly 100 days ago.", 15, 0.90, 100, None),
            ],
        },
    ]


def seed_mock_radar_data(
    session: Session,
    *,
    reference_time: datetime | None = None,
    actor: str = "seed_mock",
) -> dict[str, Any]:
    """Idempotently seed fictional MOCK companies, sources, audits, signals, and scores."""
    ref = reference_time or datetime.now(timezone.utc)
    catalog = _build_mock_catalog(ref)

    scan_job = ScanJob(
        scan_type="mock_seed",
        query_params={"dataset": "phase_3_mock_v1", "company_count": len(catalog)},
        data_mode="mock",
        status="running",
        items_fetched=len(catalog),
        started_at=ref,
    )
    session.add(scan_job)
    session.flush()

    companies_created = 0
    companies_existing = 0
    signals_upserted = 0
    scores_updated = 0

    for item in catalog:
        norm_name = normalize_company_name(item["legal_name"])
        company = session.scalar(
            select(Company).where(
                Company.normalized_name == norm_name,
                Company.country == item["country"],
                Company.city == item["city"],
            )
        )

        if company is None:
            company = Company(
                legal_name=item["legal_name"],
                normalized_name=norm_name,
                industry=item["industry"],
                country=item["country"],
                city=item["city"],
                full_address=item.get("full_address"),
                latitude=item.get("latitude"),
                longitude=item.get("longitude"),
                registry_number=item.get("registry_number"),
                website_url=item.get("website_url"),
                website_domain=extract_domain(item.get("website_url")),
                website_status=item["website_status"],
                incorporated_date=item.get("incorporated_date"),
                public_phone=item.get("public_phone"),
                notes=item.get("notes"),
                is_mock=True,
            )
            session.add(company)
            session.flush()
            companies_created += 1
        else:
            companies_existing += 1

        # Idempotent MOCK CompanySource citation
        source_url = item.get("website_url") or f"https://mock-directory.example/companies/{norm_name.replace(' ', '-')}"
        existing_source = session.scalar(
            select(CompanySource).where(
                CompanySource.company_id == company.id,
                CompanySource.source_type == "mock",
                CompanySource.source_url == source_url,
            )
        )
        if existing_source is None:
            session.add(
                CompanySource(
                    company_id=company.id,
                    scan_job_id=scan_job.id,
                    source_type="mock",
                    source_name="Phase 3 Synthetic Seed (MOCK)",
                    source_url=source_url,
                    attribution_text=MOCK_ATTRIBUTION,
                    raw_excerpt={"label": "MOCK", "industry": item["industry"]},
                    is_mock=True,
                    fetched_at=ref,
                )
            )

        # Idempotent WebsiteAudit snapshot (if specified)
        audit_data = item.get("audit")
        if audit_data and item.get("website_url"):
            existing_audit = session.scalar(
                select(WebsiteAudit).where(
                    WebsiteAudit.company_id == company.id,
                    WebsiteAudit.audit_engine == "mock",
                    WebsiteAudit.audited_url == item["website_url"],
                )
            )
            if existing_audit is None:
                session.add(
                    WebsiteAudit(
                        company_id=company.id,
                        audited_url=item["website_url"],
                        audit_engine="mock",
                        is_reachable=True,
                        http_status=200,
                        has_https=audit_data["has_https"],
                        ssl_valid=audit_data["ssl_valid"],
                        mobile_friendly=audit_data["mobile_friendly"],
                        performance_score=audit_data["performance_score"],
                        seo_score=audit_data["seo_score"],
                        accessibility_score=audit_data["accessibility_score"],
                        best_practices_score=audit_data["best_practices_score"],
                        broken_links_count=audit_data["broken_links_count"],
                        detected_tech=audit_data["detected_tech"],
                        issues_json=audit_data["issues_json"],
                        source_url=item["website_url"],
                        is_mock=True,
                        audited_at=_days_ago(ref, 3),
                    )
                )

        # Idempotent OpportunitySignal upserts
        signal_inputs: list[SignalInput] = []
        for cat, code, title, evidence, pts, conf, age_days, exp_in_days in item["signals"]:
            sig_url = f"https://mock-signals.example/{norm_name.replace(' ', '-')}/{code}"
            detected_at = _days_ago(ref, age_days)
            expires_at = _days_from_now(ref, exp_in_days) if exp_in_days is not None else None

            existing_sig = session.scalar(
                select(OpportunitySignal).where(
                    OpportunitySignal.company_id == company.id,
                    OpportunitySignal.signal_code == code,
                    OpportunitySignal.source_url == sig_url,
                )
            )
            if existing_sig is None:
                session.add(
                    OpportunitySignal(
                        company_id=company.id,
                        category=cat,
                        signal_code=code,
                        title=title,
                        evidence_summary=evidence,
                        source_url=sig_url,
                        base_points=float(pts),
                        confidence=float(conf),
                        is_active=True,
                        is_mock=True,
                        detected_at=detected_at,
                        expires_at=expires_at,
                    )
                )
            else:
                existing_sig.category = cat
                existing_sig.title = title
                existing_sig.evidence_summary = evidence
                existing_sig.base_points = float(pts)
                existing_sig.confidence = float(conf)
                existing_sig.is_active = True
                existing_sig.is_mock = True
                existing_sig.detected_at = detected_at
                existing_sig.expires_at = expires_at
            signals_upserted += 1

            signal_inputs.append(
                SignalInput(
                    signal_code=code,
                    category=cat,
                    title=title,
                    evidence_summary=evidence,
                    source_url=sig_url,
                    base_points=float(pts),
                    confidence=float(conf),
                    detected_at=detected_at,
                    expires_at=expires_at,
                    is_active=True,
                )
            )

        # Deterministic score calculation + idempotent upsert (never duplicates score rows!)
        score_result = calculate_opportunity_score(
            company.legal_name,
            signal_inputs,
            reference_time=ref,
        )
        existing_score = session.scalar(
            select(OpportunityScore).where(
                OpportunityScore.company_id == company.id,
                OpportunityScore.scoring_version == score_result.scoring_version,
            )
        )
        if existing_score is None:
            session.add(
                OpportunityScore(
                    company_id=company.id,
                    total_score=score_result.total_score,
                    priority_tier=score_result.priority_tier,
                    category_breakdown=score_result.category_breakdown,
                    analysis_engine=score_result.analysis_engine,
                    summary_text=score_result.summary_text,
                    recommended_service=score_result.recommended_service,
                    scoring_version=score_result.scoring_version,
                    is_mock=True,
                    calculated_at=ref,
                )
            )
        else:
            existing_score.total_score = score_result.total_score
            existing_score.priority_tier = score_result.priority_tier
            existing_score.category_breakdown = score_result.category_breakdown
            existing_score.analysis_engine = score_result.analysis_engine
            existing_score.summary_text = score_result.summary_text
            existing_score.recommended_service = score_result.recommended_service
            existing_score.is_mock = True
            existing_score.calculated_at = ref
        scores_updated += 1

    scan_job.status = "completed"
    scan_job.companies_created = companies_created
    scan_job.signals_created = signals_upserted
    scan_job.finished_at = datetime.now(timezone.utc)

    session.add(
        AuditLog(
            actor=actor,
            action="radar.mock_seed",
            entity_type="scan_job",
            entity_id=scan_job.id,
            details_json={
                "companies_created": companies_created,
                "companies_existing": companies_existing,
                "signals_upserted": signals_upserted,
                "scores_updated": scores_updated,
            },
            is_mock=True,
        )
    )
    session.commit()

    return {
        "scan_job_id": scan_job.id,
        "dataset": "phase_3_mock_v1",
        "is_mock": True,
        "companies_created": companies_created,
        "companies_existing": companies_existing,
        "signals_upserted": signals_upserted,
        "scores_updated": scores_updated,
    }


def main() -> None:
    """CLI entry point to initialize DB and seed fictional Phase 3 MOCK data."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    init_db()
    factory = get_session_factory()
    with factory() as session:
        result = seed_mock_radar_data(session)
        logger.info("Seeded Phase 3 MOCK data: %s", result)


if __name__ == "__main__":
    main()
