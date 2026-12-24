"""Comprehensive Phase 6 tests: classifier, parsers, XML safety, API, dedup, expiry, and Radar sync."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.rate_limit import OutboundRateLimiter
from app.db.models import OpportunityScore, OpportunitySignal, PublicOpportunity
from app.services.opportunities.classifier import classify_public_item
from app.services.opportunities.connectors import (
    PublicSourceError,
    RawPublicOpportunity,
    fetch_custom_rss_feed,
    fetch_public_source,
    parse_arbeitnow_payload,
    parse_hn_hiring_payload,
    parse_remoteok_payload,
    parse_remotive_payload,
    parse_rss_xml,
)

REF_TIME = datetime(2026, 12, 24, 12, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "title,desc,expected_type,expect_score",
    [
        ("Senior React Web Developer", "Build frontend interfaces with TypeScript.", "developer_hiring", True),
        ("RFP: Website Redesign Project", "Seeking partner to redesign our website.", "website_redesign", True),
        ("Launch Shopify E-commerce Store", "Need online store and checkout flow.", "ecommerce_development", True),
        ("Public Tender for Corporate Website Development", "Build a new website and CMS portal.", "website_development", True),
        ("Custom Software Development Partner", "Build internal web application and ERP integration.", "software_development", True),
        ("Legacy Platform Cloud Modernization", "Replatform and technical debt modernization.", "technology_modernization", True),
        ("Expanding into Dubai with New Office", "Opening new office and warehouse facility.", "business_expansion", False),
        ("Series A Funding to Build E-commerce Platform", "New funding to expand online store and software team.", "ecommerce_development", True),
        ("Opening New Office & Digital Portal", "Business expansion launching a customer website.", "business_expansion", True),
    ],
)
def test_classifier_covers_all_seven_categories_and_non_digital_rule(
    title: str,
    desc: str,
    expected_type: str,
    expect_score: bool,
) -> None:
    res = classify_public_item(
        title=title,
        description=desc,
        published_at=REF_TIME - timedelta(days=3),
        reference_time=REF_TIME,
    )
    assert res is not None
    assert res.opportunity_type == expected_type
    assert res.contributes_to_score is expect_score
    assert res.classification_reason


def test_old_vacancy_marked_expired_and_scores_zero() -> None:
    res = classify_public_item(
        title="Full-Stack Web Developer",
        description="React and FastAPI developer.",
        source_type="job_feed",
        published_at=REF_TIME - timedelta(days=90),
        reference_time=REF_TIME,
        max_age_days=45,
    )
    assert res is not None
    assert res.verification_status == "expired"
    assert res.contributes_to_score is False
    assert res.base_points == 0.0


def test_ordinary_office_news_irrelevant_returns_none() -> None:
    res = classify_public_item(
        title="Annual Charity Picnic Photos",
        description="Team gathered outdoors for lunch.",
        reference_time=REF_TIME,
    )
    assert res is None


def test_public_job_parsers_and_rss_xml_safety() -> None:
    rok = parse_remoteok_payload(
        [
            {"legal": "header"},
            {
                "company": "GulfDev Co",
                "position": "React Frontend Developer",
                "url": "https://remoteok.com/remote-jobs/123",
                "location": "Dubai",
                "tags": ["react", "typescript"],
                "date": "2026-12-20T10:00:00+00:00",
            },
        ]
    )
    assert len(rok) == 1
    assert rok[0].city == "Dubai"
    assert rok[0].country == "UAE"

    arb = parse_arbeitnow_payload(
        {
            "data": [
                {
                    "company_name": "EuroWeb GmbH",
                    "title": "Backend Python Developer",
                    "url": "https://arbeitnow.com/jobs/1",
                    "location": "Remote",
                    "remote": True,
                    "created_at": 1766500000,
                }
            ]
        }
    )
    assert len(arb) == 1

    rem = parse_remotive_payload(
        {
            "jobs": [
                {
                    "company_name": "CloudApps",
                    "title": "Full-stack Engineer",
                    "url": "https://remotive.com/jobs/1",
                    "candidate_required_location": "Worldwide",
                    "publication_date": "2026-12-21T08:00:00",
                }
            ]
        }
    )
    assert len(rem) == 1

    hn = parse_hn_hiring_payload(
        {
            "hits": [
                {
                    "objectID": "999888",
                    "comment_text": "AcmeTech | Senior Web Developer | Remote / Dubai<p>Building React portals.",
                    "created_at": "2026-12-19T12:00:00Z",
                }
            ]
        }
    )
    assert len(hn) == 1
    assert hn[0].company_name == "AcmeTech"
    assert hn[0].city == "Dubai"

    rss = parse_rss_xml(
        """<rss version="2.0"><channel><item>
          <title>Emirates Tech Co - Website Redesign RFP</title>
          <link>https://news.example/rfp-1</link>
          <description>Seeking agency for corporate website redesign.</description>
          <pubDate>Mon, 21 Dec 2026 10:00:00 GMT</pubDate>
        </item></channel></rss>""",
        source_name="Dubai Tenders Feed",
        default_country="UAE",
        default_city="Dubai",
    )
    assert len(rss) == 1
    assert rss[0].company_name == "Emirates Tech Co"

    with pytest.raises(PublicSourceError):
        parse_rss_xml("<!DOCTYPE foo [<!ENTITY xxe 'boom'>]><rss></rss>", source_name="Bad")


def test_public_source_uses_sqlite_cache(db_session: Session) -> None:
    calls = {"count": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(
            200,
            json={"jobs": [{"company_name": "CacheCorp", "title": "React Developer", "url": "https://remotive.com/j/1"}]},
        )

    limiter = OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=10)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        _, cached_1 = fetch_public_source(db_session, "remotive", client=client, limiter=limiter)
        _, cached_2 = fetch_public_source(db_session, "remotive", client=client, limiter=limiter)
    assert cached_1 is False
    assert cached_2 is True
    assert calls["count"] == 1


def test_custom_rss_blocks_ssrf_urls(db_session: Session) -> None:
    with pytest.raises(PublicSourceError) as exc:
        fetch_custom_rss_feed(db_session, "http://127.0.0.1/feed.xml")
    assert exc.value.status_code == 400


def test_opportunities_scan_dedup_non_digital_rule_and_filters(
    api_client: TestClient,
    db_session: Session,
    monkeypatch,
) -> None:
    fresh = datetime.now(timezone.utc) - timedelta(days=2)
    stale = datetime.now(timezone.utc) - timedelta(days=90)

    mock_items = [
        RawPublicOpportunity(
            company_name="DesertCode LLC",
            title="Hiring Senior React & TypeScript Developer",
            description="Looking for a frontend web developer in Dubai.",
            source_name="Remotive",
            source_type="job_feed",
            source_url="https://jobs.example/desertcode-react",
            city="Dubai",
            country="UAE",
            published_at=fresh,
            tags=["react", "typescript"],
        ),
        RawPublicOpportunity(
            company_name="Sandstone Logistics",
            title="Opening new warehouse office in Dubai",
            description="Physical business expansion into Jebel Ali.",
            source_name="Public RSS",
            source_type="rss_announcement",
            source_url="https://news.example/sandstone-warehouse",
            city="Dubai",
            country="UAE",
            published_at=fresh,
            tags=["news"],
        ),
        RawPublicOpportunity(
            company_name="OldVacancy Corp",
            title="Web Developer Needed",
            description="Old posting from 90 days ago.",
            source_name="Remotive",
            source_type="job_feed",
            source_url="https://jobs.example/old-vacancy",
            city="London",
            country="UK",
            published_at=stale,
            tags=["web"],
        ),
    ]

    monkeypatch.setattr(
        "app.api.v1.opportunities.fetch_public_source",
        lambda *_args, **_kwargs: (mock_items, False),
    )

    scan_1 = api_client.post("/api/v1/opportunities/scan", json={"sources": ["remotive"]})
    assert scan_1.status_code == 200
    s1 = scan_1.json()
    assert s1["total_created"] == 3
    assert s1["signals_synced"] == 1  # ONLY fresh DesertCode digital hiring synced!

    # Second scan must NOT duplicate opportunities or Radar signals!
    scan_2 = api_client.post("/api/v1/opportunities/scan", json={"sources": ["remotive"]})
    assert scan_2.status_code == 200
    assert scan_2.json()["total_created"] == 0
    assert scan_2.json()["total_duplicates_skipped"] == 3
    assert int(db_session.scalar(select(func.count()).select_from(PublicOpportunity)) or 0) == 3

    # Verify overall summary counts (across all countries) + UAE-filtered items
    feed = api_client.get("/api/v1/opportunities", params={"country": "UAE", "sort_by": "highest_score"}).json()
    assert feed["total"] == 2
    assert feed["summary"]["total"] == 3
    assert feed["summary"]["developer_hiring"] == 2  # DesertCode (UAE) + expired OldVacancy (UK)
    assert feed["summary"]["business_expansion"] == 1

    desert = next(i for i in feed["items"] if i["company_name"] == "DesertCode LLC")
    sandstone = next(i for i in feed["items"] if i["company_name"] == "Sandstone Logistics")
    assert desert["contributes_to_score"] is True
    assert desert["radar_score"] > 0
    assert sandstone["contributes_to_score"] is False
    assert (sandstone["radar_score"] or 0) == 0

    detail = api_client.get(f"/api/v1/opportunities/{desert['id']}").json()
    assert detail["radar_signal_points"] > 0
    assert detail["source_url"] == "https://jobs.example/desertcode-react"

    # Verify old vacancy expired with 0 pts
    old_row = api_client.get("/api/v1/opportunities", params={"search": "OldVacancy"}).json()["items"][0]
    assert old_row["verification_status"] == "expired"
    assert old_row["contributes_to_score"] is False

    # Check Radar signal DB count strictly == 1 (no non-digital/expired leak)
    pub_sigs = int(
        db_session.scalar(
            select(func.count())
            .select_from(OpportunitySignal)
            .where(OpportunitySignal.signal_code.like("public_%"))
        )
        or 0
    )
    assert pub_sigs == 1
    assert int(db_session.scalar(select(func.count()).select_from(OpportunityScore)) or 0) >= 1


def test_opportunities_meta_and_404(api_client: TestClient) -> None:
    meta = api_client.get("/api/v1/opportunities/meta")
    assert meta.status_code == 200
    assert len(meta.json()["categories"]) == 7
    assert api_client.get("/api/v1/opportunities/00000000-0000-0000-0000-000000000099").status_code == 404
