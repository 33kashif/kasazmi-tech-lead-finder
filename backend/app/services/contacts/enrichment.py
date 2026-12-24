"""Safe, cached, rate-limited public contact enrichment service (Phase 7).

Reuses Phase 5 SSRF-safe fetching, redirect validation, and robots.txt checking from
`app.services.auditing.engine`. Never sends emails, never guesses addresses, and never
requests live internet URLs for MOCK records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import logging
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import OutboundRateLimiter, RateLimitExceededError
from app.core.ssrf_guard import (
    ALLOWED_DEFAULT_PORTS,
    ResolverFn,
    UnsafeUrlError,
    default_dns_resolver,
    validate_public_url,
)
from app.db.models import Company, CompanySource, HttpCache
from app.services.auditing.engine import _check_robots_txt, _safe_stream_get
from app.services.contacts.extractor import (
    ExtractedContact,
    classify_business_email,
    discover_contact_and_about_pages,
    email_verification_status,
    extract_contacts_from_html,
    normalize_contact_value,
    normalize_domain,
)

logger = logging.getLogger(__name__)

_contacts_limiter: OutboundRateLimiter | None = None


def get_contacts_limiter() -> OutboundRateLimiter:
    global _contacts_limiter
    if _contacts_limiter is None:
        settings = get_settings()
        _contacts_limiter = OutboundRateLimiter(
            min_interval_seconds=settings.contacts_min_interval_seconds,
            daily_max_requests=settings.contacts_daily_max_requests,
        )
    return _contacts_limiter


@dataclass
class EnrichmentResult:
    """Structured outcome of a single company 'Find Public Contacts' run."""

    extracted_contacts: list[ExtractedContact] = field(default_factory=list)
    pages_visited: list[str] = field(default_factory=list)
    pages_from_cache: list[str] = field(default_factory=list)
    robots_blocked_urls: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    osm_contacts_checked: int = 0
    skipped_reason: str | None = None


def _read_cached_html(session: Session, url: str) -> str | None:
    key = hashlib.sha256(f"contact_html|{url}".encode("utf-8")).hexdigest()
    cached = session.get(HttpCache, key)
    if cached is None:
        return None
    expires = cached.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        return None
    payload = cached.response_payload
    if isinstance(payload, dict) and isinstance(payload.get("html"), str):
        return payload["html"]
    return None


def _write_cached_html(session: Session, url: str, html: str) -> None:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=settings.contacts_cache_ttl_hours)
    key = hashlib.sha256(f"contact_html|{url}".encode("utf-8")).hexdigest()
    existing = session.get(HttpCache, key)
    # Keep cache footprint modest per page (max 400k chars).
    payload = {"html": html[:400_000], "url": url}
    if existing is None:
        session.add(
            HttpCache(
                cache_key=key,
                provider="contact_intel",
                request_summary=url[:500],
                response_payload=payload,
                fetched_at=now,
                expires_at=expires,
            )
        )
    else:
        existing.response_payload = payload
        existing.fetched_at = now
        existing.expires_at = expires
    session.flush()


def collect_existing_osm_contacts(session: Session, company: Company) -> list[ExtractedContact]:
    """Pull already-collected public business contacts from Company/OSM provenance."""
    items: list[ExtractedContact] = []
    osm_source = session.scalar(
        select(CompanySource)
        .where(
            CompanySource.company_id == company.id,
            CompanySource.source_type == "osm",
        )
        .order_by(CompanySource.fetched_at.desc())
    )
    if osm_source is None and not (company.public_contact_email or company.public_phone or company.full_address):
        return items

    source_type = "mock" if company.is_mock else ("osm" if osm_source else "public_directory")
    source_url = (
        osm_source.source_url
        if osm_source is not None
        else (company.website_url or f"https://kasazmi.local/company/{company.id}")
    )
    website_domain = company.website_domain or normalize_domain(company.website_url)

    if company.public_contact_email:
        ctype = classify_business_email(company.public_contact_email)
        if ctype:
            status, conf = email_verification_status(
                company.public_contact_email,
                website_domain=website_domain,
                source_type="osm" if osm_source else "public_directory",
            )
            items.append(
                ExtractedContact(
                    contact_type=ctype,
                    contact_value=company.public_contact_email.strip().lower(),
                    normalized_value=normalize_contact_value(ctype, company.public_contact_email),
                    source_type=source_type,
                    source_url=source_url,
                    verification_status=status,
                    confidence_level=conf,
                    evidence_excerpt="Collected from existing OpenStreetMap / company record.",
                )
            )

    if company.public_phone:
        items.append(
            ExtractedContact(
                contact_type="business_phone",
                contact_value=company.public_phone.strip()[:60],
                normalized_value=normalize_contact_value("business_phone", company.public_phone),
                source_type=source_type,
                source_url=source_url,
                verification_status="publicly_listed",
                confidence_level="medium",
                evidence_excerpt="Collected from existing OpenStreetMap / company record.",
            )
        )

    if company.full_address and len(company.full_address.strip()) >= 8:
        addr = company.full_address.strip()[:300]
        items.append(
            ExtractedContact(
                contact_type="business_address",
                contact_value=addr,
                normalized_value=normalize_contact_value("business_address", addr),
                source_type=source_type,
                source_url=source_url,
                verification_status="publicly_listed",
                confidence_level="medium",
                evidence_excerpt="Collected from existing OpenStreetMap / company record.",
            )
        )

    return items


def _fetch_page_safely(
    session: Session,
    url: str,
    *,
    use_cache: bool,
    client: httpx.Client,
    limiter: OutboundRateLimiter,
    user_agent: str,
    resolver: ResolverFn,
    allowed_ports: frozenset[int],
    allow_private_ips: bool,
) -> tuple[str | None, str, bool, str | None]:
    """Return `(html_or_none, final_url, from_cache, warning_or_none)`."""
    try:
        validated = validate_public_url(
            url,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
    except UnsafeUrlError as exc:
        return None, url, False, f"Blocked unsafe URL ({url}): {exc}"

    if use_cache:
        cached_html = _read_cached_html(session, validated.url)
        if cached_html is not None:
            return cached_html, validated.url, True, None

    robots_allowed, _ = _check_robots_txt(
        validated.url,
        client=client,
        user_agent=user_agent,
        resolver=resolver,
        allowed_ports=allowed_ports,
        allow_private_ips=allow_private_ips,
    )
    if not robots_allowed:
        return None, validated.url, False, f"robots.txt disallows automated access for {validated.url}"

    try:
        limiter.acquire(block=False)
    except RateLimitExceededError as exc:
        return None, validated.url, False, str(exc)

    try:
        res = _safe_stream_get(
            validated.url,
            client=client,
            user_agent=user_agent,
            max_bytes=1_000_000,
            max_redirects=4,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
    except UnsafeUrlError as exc:
        return None, validated.url, False, f"Blocked unsafe redirect/content for {validated.url}: {exc}"
    except httpx.TimeoutException:
        return None, validated.url, False, f"Timed out fetching {validated.url}."
    except httpx.RequestError as exc:
        return None, validated.url, False, f"Could not reach {validated.url} ({type(exc).__name__})."

    if res.status_code != 200:
        return None, res.final_url, False, f"{res.final_url} returned HTTP {res.status_code}."

    content_type = res.headers.get("content-type", "").lower()
    if content_type and "html" not in content_type and "text/plain" not in content_type:
        return None, res.final_url, False, f"Skipped non-HTML content ({content_type}) at {res.final_url}."

    html = res.body_bytes.decode("utf-8", errors="replace")
    _write_cached_html(session, validated.url, html)
    if res.final_url != validated.url:
        _write_cached_html(session, res.final_url, html)
    return html, res.final_url, False, None


def enrich_company_public_contacts(
    session: Session,
    company: Company,
    *,
    use_cache: bool = True,
    http_client: httpx.Client | None = None,
    limiter: OutboundRateLimiter | None = None,
    resolver: ResolverFn = default_dns_resolver,
    allowed_ports: frozenset[int] = ALLOWED_DEFAULT_PORTS,
    allow_private_ips: bool = False,
) -> EnrichmentResult:
    """Check existing OSM contacts and visit permitted official pages to extract public contacts."""
    settings = get_settings()
    result = EnrichmentResult()

    # Step 1: Always inspect existing OSM/stored company fields first.
    osm_contacts = collect_existing_osm_contacts(session, company)
    result.osm_contacts_checked = len(osm_contacts)
    result.extracted_contacts.extend(osm_contacts)

    if company.is_mock and not allow_private_ips:
        result.skipped_reason = (
            "Company is labeled MOCK (.example placeholder domain); live HTTP fetching is skipped."
        )
        return result

    if not company.website_url or not company.website_url.strip():
        result.skipped_reason = (
            "No official website URL on file; checked existing OpenStreetMap/company fields only."
        )
        return result

    parsed = urlparse(company.website_url.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        result.warnings.append(f"Stored website URL is not a valid HTTP/HTTPS URL: {company.website_url}")
        return result

    active_limiter = limiter or get_contacts_limiter()
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=settings.contacts_timeout_seconds, verify=True)

    try:
        website_domain = company.website_domain or normalize_domain(company.website_url)

        # Step 2: Fetch homepage safely.
        home_html, home_final_url, home_cached, home_warn = _fetch_page_safely(
            session,
            company.website_url.strip(),
            use_cache=use_cache,
            client=client,
            limiter=active_limiter,
            user_agent=settings.contacts_user_agent,
            resolver=resolver,
            allowed_ports=allowed_ports,
            allow_private_ips=allow_private_ips,
        )
        if home_warn:
            if "robots.txt" in home_warn:
                result.robots_blocked_urls.append(company.website_url.strip())
            result.warnings.append(home_warn)
        if home_html is None:
            return result

        if home_cached:
            result.pages_from_cache.append(home_final_url)
        else:
            result.pages_visited.append(home_final_url)

        result.extracted_contacts.extend(
            extract_contacts_from_html(
                home_html,
                page_url=home_final_url,
                source_type="official_website",
                website_domain=website_domain,
            )
        )

        # Step 3: Discover & visit up to (contacts_max_pages - 1) contact/about pages.
        secondary_limit = max(0, settings.contacts_max_pages - 1)
        discovered_pages = discover_contact_and_about_pages(
            home_html,
            home_final_url,
            max_secondary_pages=secondary_limit,
        )
        for page_url, src_type in discovered_pages:
            # Save discovered contact page link itself immediately.
            if src_type == "contact_page":
                result.extracted_contacts.append(
                    ExtractedContact(
                        contact_type="contact_page",
                        contact_value=page_url,
                        normalized_value=normalize_contact_value("contact_page", page_url),
                        source_type="official_website",
                        source_url=home_final_url,
                        verification_status="publicly_listed",
                        confidence_level="medium",
                        evidence_excerpt=f"Linked from {home_final_url}",
                    )
                )

            sec_html, sec_final_url, sec_cached, sec_warn = _fetch_page_safely(
                session,
                page_url,
                use_cache=use_cache,
                client=client,
                limiter=active_limiter,
                user_agent=settings.contacts_user_agent,
                resolver=resolver,
                allowed_ports=allowed_ports,
                allow_private_ips=allow_private_ips,
            )
            if sec_warn:
                if "robots.txt" in sec_warn:
                    result.robots_blocked_urls.append(page_url)
                result.warnings.append(sec_warn)
                continue
            if sec_html is None:
                continue

            if sec_cached:
                result.pages_from_cache.append(sec_final_url)
            else:
                result.pages_visited.append(sec_final_url)

            # Promote contact page verification status once actually fetched with HTTP 200.
            if src_type == "contact_page":
                result.extracted_contacts.append(
                    ExtractedContact(
                        contact_type="contact_page",
                        contact_value=sec_final_url,
                        normalized_value=normalize_contact_value("contact_page", sec_final_url),
                        source_type="contact_page",
                        source_url=sec_final_url,
                        verification_status="website_verified",
                        confidence_level="high",
                        evidence_excerpt=f"Verified HTTP 200 contact page: {sec_final_url}",
                    )
                )

            result.extracted_contacts.extend(
                extract_contacts_from_html(
                    sec_html,
                    page_url=sec_final_url,
                    source_type=src_type,
                    website_domain=website_domain,
                )
            )
    finally:
        if owns_client:
            client.close()

    return result
