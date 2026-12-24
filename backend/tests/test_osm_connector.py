"""Unit tests for Overpass QL building, parsing, rate limiting, caching, and error handling."""

from datetime import datetime, timezone
import json

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.rate_limit import OutboundRateLimiter, RateLimitExceededError
from app.services.connectors.osm_overpass import (
    OverpassServiceError,
    build_overpass_query,
    fetch_overpass_businesses,
    parse_overpass_elements,
    validate_overpass_url,
)

SAMPLE_OVERPASS_RESPONSE = {
    "version": 0.6,
    "elements": [
        {
            "type": "node",
            "id": 1001,
            "lat": 25.1869,
            "lon": 55.2651,
            "tags": {
                "name": "Gulf Shield Security LLC",
                "office": "security",
                "website": "https://gulfshield-test.example",
                "contact:phone": "+971 4 555 2001",
                "contact:email": "info@gulfshield-test.example",
                "addr:street": "Al Abraj Street",
                "addr:city": "Dubai",
                "addr:country": "AE",
            },
        },
        {
            "type": "way",
            "id": 2002,
            "center": {"lat": 25.1901, "lon": 55.2712},
            "tags": {
                "name:en": "Emerald Clean Facilities",
                "office": "cleaning",
                "phone": "+971 4 555 2002",
            },
        },
        {
            # Unnamed OSM element — must be skipped (never invent business names!)
            "type": "node",
            "id": 3003,
            "lat": 25.1910,
            "lon": 55.2720,
            "tags": {"office": "construction"},
        },
        {
            # Invalid javascript: website & invalid coords — must sanitize safely to NULL!
            "type": "node",
            "id": 4004,
            "lat": 999.0,
            "lon": -500.0,
            "tags": {
                "name": "Skyline Demo Logistics",
                "office": "logistics",
                "website": "javascript:alert(1)",
                "email": "not-an-email",
            },
        },
    ],
}


def test_build_overpass_query_uses_bounded_safe_selectors() -> None:
    query = build_overpass_query(
        latitude=25.1865,
        longitude=55.2644,
        radius_km=3.0,
        industries=["security", "logistics"],
    )
    assert "[out:json]" in query
    assert "around:3000,25.18650,55.26440" in query
    assert '["office"="security"]' in query
    assert '["office"="logistics"]' in query
    assert "out center tags 120;" in query


def test_validate_overpass_url_blocks_unlisted_hosts() -> None:
    assert validate_overpass_url("https://overpass-api.de/api/interpreter")
    with pytest.raises(OverpassServiceError):
        validate_overpass_url("http://overpass-api.de/api/interpreter")
    with pytest.raises(OverpassServiceError):
        validate_overpass_url("https://evil.example/api")


def test_parse_overpass_elements_never_invents_missing_fields() -> None:
    items = parse_overpass_elements(
        SAMPLE_OVERPASS_RESPONSE,
        default_city="Dubai",
        default_country="UAE",
        requested_industries=["security", "cleaning", "logistics"],
    )
    assert len(items) == 3  # Unnamed node 3003 skipped!

    shield = items[0]
    assert shield.osm_id == "node/1001"
    assert shield.osm_url == "https://www.openstreetmap.org/node/1001"
    assert shield.industry == "Security companies"
    assert shield.country == "UAE"
    assert shield.website_status == "active"
    assert shield.public_contact_email == "info@gulfshield-test.example"

    clean = items[1]
    assert clean.osm_id == "way/2002"
    assert clean.latitude == 25.1901
    assert clean.website_url is None
    assert clean.website_status == "none_found"
    assert clean.public_contact_email is None
    assert clean.full_address is None

    logistics = items[2]
    assert logistics.latitude is None
    assert logistics.longitude is None
    assert logistics.website_url is None
    assert logistics.public_contact_email is None


def test_parse_malformed_response_raises_friendly_error() -> None:
    with pytest.raises(OverpassServiceError):
        parse_overpass_elements("not-a-dict", default_city="Dubai", default_country="UAE", requested_industries=[])
    with pytest.raises(OverpassServiceError):
        parse_overpass_elements({"wrong": 1}, default_city="Dubai", default_country="UAE", requested_industries=[])


def test_outbound_rate_limiter_enforces_interval_and_daily_cap() -> None:
    limiter = OutboundRateLimiter(min_interval_seconds=60.0, daily_max_requests=2)
    limiter.acquire(block=False)
    with pytest.raises(RateLimitExceededError):
        limiter.acquire(block=False)

    cap_limiter = OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=1)
    cap_limiter.acquire(block=False)
    with pytest.raises(RateLimitExceededError):
        cap_limiter.acquire(block=False)


def test_fetch_overpass_caches_results_in_sqlite(db_session: Session) -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        assert "overpass-api.de" in str(request.url)
        return httpx.Response(200, text=json.dumps(SAMPLE_OVERPASS_RESPONSE))

    transport = httpx.MockTransport(handler)
    limiter = OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=10)

    with httpx.Client(transport=transport) as client:
        first, cached_1, _ = fetch_overpass_businesses(
            db_session,
            latitude=25.1865,
            longitude=55.2644,
            radius_km=3.0,
            city="Dubai",
            country="UAE",
            industries=["security", "cleaning", "logistics"],
            http_client=client,
            limiter=limiter,
        )
        second, cached_2, _ = fetch_overpass_businesses(
            db_session,
            latitude=25.1865,
            longitude=55.2644,
            radius_km=3.0,
            city="Dubai",
            country="UAE",
            industries=["security", "cleaning", "logistics"],
            http_client=client,
            limiter=limiter,
        )

    assert cached_1 is False
    assert cached_2 is True
    assert calls["count"] == 1  # Second identical query served strictly from SQLite cache!
    assert len(first) == len(second) == 3


def test_fetch_overpass_handles_timeout_and_server_errors(db_session: Session) -> None:
    limiter = OutboundRateLimiter(min_interval_seconds=0.0, daily_max_requests=10)

    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as client:
        with pytest.raises(OverpassServiceError) as exc_info:
            fetch_overpass_businesses(
                db_session,
                latitude=25.18,
                longitude=55.26,
                radius_km=2.0,
                city="Dubai",
                country="UAE",
                industries=["security"],
                use_cache=False,
                http_client=client,
                limiter=limiter,
            )
        assert exc_info.value.status_code == 504

    def rate_limit_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="Too many requests")

    with httpx.Client(transport=httpx.MockTransport(rate_limit_handler)) as client:
        with pytest.raises(OverpassServiceError) as exc_info:
            fetch_overpass_businesses(
                db_session,
                latitude=25.18,
                longitude=55.26,
                radius_km=2.0,
                city="Dubai",
                country="UAE",
                industries=["cleaning"],
                use_cache=False,
                http_client=client,
                limiter=limiter,
            )
        assert exc_info.value.status_code == 429
    assert datetime.now(timezone.utc) is not None
