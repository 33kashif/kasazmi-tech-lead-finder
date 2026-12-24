"""Free, policy-respecting public job feed & RSS announcement connectors (Phase 6).

Strictly NO LinkedIn scraping, NO login-walled sites, NO CAPTCHA bypass,
NO paywall circumvention. All custom RSS URLs pass SSRF validation + robots.txt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import logging
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
import xml.etree.ElementTree as ET

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import OutboundRateLimiter, RateLimitExceededError
from app.core.ssrf_guard import UnsafeUrlError, validate_public_url
from app.db.models import HttpCache

logger = logging.getLogger(__name__)

_opps_limiter: OutboundRateLimiter | None = None


def get_opportunities_limiter() -> OutboundRateLimiter:
    global _opps_limiter
    if _opps_limiter is None:
        settings = get_settings()
        _opps_limiter = OutboundRateLimiter(
            min_interval_seconds=settings.opportunities_min_interval_seconds,
            daily_max_requests=settings.opportunities_daily_max_requests,
        )
    return _opps_limiter


class PublicSourceError(Exception):
    """Safe, user-friendly error raised when a public opportunity feed fails."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class RawPublicOpportunity:
    """Unclassified public posting parsed from a permitted feed."""

    company_name: str
    title: str
    description: str
    source_name: str
    source_type: str
    source_url: str
    city: str
    country: str
    published_at: datetime | None
    tags: list[str]


SOURCE_CATALOG: list[dict[str, str]] = [
    {
        "key": "remoteok",
        "name": "Remote OK (Public JSON API)",
        "url": "https://remoteok.com/api?tags=dev",
        "attribution": "Powered by Remote OK (links back to original postings)",
        "limitations": "Mostly remote tech jobs; limited Dubai on-site coverage.",
    },
    {
        "key": "arbeitnow",
        "name": "Arbeitnow (Public Job Board API)",
        "url": "https://www.arbeitnow.com/api/job-board-api",
        "attribution": "Powered by Arbeitnow (public ATS job feed)",
        "limitations": "Strongest coverage in Europe/remote; UAE postings occasional.",
    },
    {
        "key": "remotive",
        "name": "Remotive (Public Software Dev API)",
        "url": "https://remotive.com/api/remote-jobs?category=software-dev&limit=30",
        "attribution": "Powered by Remotive (attribute & link back to original job)",
        "limitations": "Remote software roles only; rate-limited public endpoint.",
    },
    {
        "key": "hn_hiring",
        "name": "Hacker News Who Is Hiring (Algolia API)",
        "url": "https://hn.algolia.com/api/v1/search_by_date?tags=comment&query=Ask%20HN:%20Who%20is%20hiring&hitsPerPage=30",
        "attribution": "Hacker News public comments via Algolia API",
        "limitations": "Unstructured comment text; best-effort company extraction.",
    },
]


def _clean_url(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip()
    parsed = urlparse(val)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return val[:1000]


def _parse_location(raw: str | None) -> tuple[str, str]:
    if not raw or not isinstance(raw, str):
        return "", ""
    loc = raw.strip()
    low = loc.lower()
    if "dubai" in low:
        return "Dubai", "UAE"
    if "abu dhabi" in low:
        return "Abu Dhabi", "UAE"
    if "uae" in low or "united arab emirates" in low:
        return "", "UAE"
    if "remote" in low:
        return "Remote", "International"
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    if len(parts) >= 2:
        return parts[0][:120], parts[-1][:100]
    return parts[0][:120] if parts else "", ""


def _parse_datetime(raw: object) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        try:
            return datetime.fromtimestamp(float(raw), tz=timezone.utc)
        except (OSError, ValueError):
            return None
    if isinstance(raw, str):
        val = raw.strip()
        if not val:
            return None
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except ValueError:
            pass
        try:
            return parsedate_to_datetime(val).astimezone(timezone.utc)
        except (TypeError, ValueError):
            return None
    return None


def parse_remoteok_payload(payload: Any) -> list[RawPublicOpportunity]:
    if not isinstance(payload, list):
        return []
    items: list[RawPublicOpportunity] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        company = str(row.get("company") or "").strip()
        title = str(row.get("position") or "").strip()
        url = _clean_url(row.get("url") or row.get("apply_url"))
        if not company or not title or not url:
            continue
        city, country = _parse_location(row.get("location") or "Remote")
        tags = [str(t) for t in row.get("tags", []) if isinstance(t, str)]
        items.append(
            RawPublicOpportunity(
                company_name=company[:255],
                title=title[:300],
                description=str(row.get("description") or ""),
                source_name="Remote OK",
                source_type="job_feed",
                source_url=url,
                city=city,
                country=country,
                published_at=_parse_datetime(row.get("date") or row.get("epoch")),
                tags=tags,
            )
        )
    return items[:40]


def parse_arbeitnow_payload(payload: Any) -> list[RawPublicOpportunity]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return []
    items: list[RawPublicOpportunity] = []
    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        company = str(row.get("company_name") or "").strip()
        title = str(row.get("title") or "").strip()
        url = _clean_url(row.get("url"))
        if not company or not title or not url:
            continue
        city, country = _parse_location(row.get("location") or ("Remote" if row.get("remote") else ""))
        tags = [str(t) for t in row.get("tags", []) if isinstance(t, str)]
        items.append(
            RawPublicOpportunity(
                company_name=company[:255],
                title=title[:300],
                description=str(row.get("description") or ""),
                source_name="Arbeitnow",
                source_type="job_feed",
                source_url=url,
                city=city,
                country=country,
                published_at=_parse_datetime(row.get("created_at")),
                tags=tags,
            )
        )
    return items[:40]


def parse_remotive_payload(payload: Any) -> list[RawPublicOpportunity]:
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        return []
    items: list[RawPublicOpportunity] = []
    for row in payload["jobs"]:
        if not isinstance(row, dict):
            continue
        company = str(row.get("company_name") or "").strip()
        title = str(row.get("title") or "").strip()
        url = _clean_url(row.get("url"))
        if not company or not title or not url:
            continue
        city, country = _parse_location(row.get("candidate_required_location") or "Remote")
        tags = [str(t) for t in row.get("tags", []) if isinstance(t, str)]
        items.append(
            RawPublicOpportunity(
                company_name=company[:255],
                title=title[:300],
                description=str(row.get("description") or ""),
                source_name="Remotive",
                source_type="job_feed",
                source_url=url,
                city=city,
                country=country,
                published_at=_parse_datetime(row.get("publication_date")),
                tags=tags,
            )
        )
    return items[:40]


def parse_hn_hiring_payload(payload: Any) -> list[RawPublicOpportunity]:
    if not isinstance(payload, dict) or not isinstance(payload.get("hits"), list):
        return []
    items: list[RawPublicOpportunity] = []
    for row in payload["hits"]:
        if not isinstance(row, dict):
            continue
        comment_text = str(row.get("comment_text") or "").strip()
        obj_id = row.get("objectID")
        if not comment_text or not obj_id:
            continue
        first_line = comment_text.split("<p>", maxsplit=1)[0]
        parts = [p.strip() for p in first_line.split("|") if p.strip()]
        if len(parts) < 2:
            continue
        company = parts[0][:120]
        role = parts[1][:240]
        if len(company) < 2 or "http" in company.lower():
            continue
        loc_text = parts[2] if len(parts) >= 3 else "Remote"
        city, country = _parse_location(loc_text)
        url = f"https://news.ycombinator.com/item?id={obj_id}"
        items.append(
            RawPublicOpportunity(
                company_name=company,
                title=role,
                description=comment_text,
                source_name="Hacker News Hiring",
                source_type="job_feed",
                source_url=url,
                city=city,
                country=country,
                published_at=_parse_datetime(row.get("created_at")),
                tags=["hacker-news", "hiring"],
            )
        )
    return items[:30]


def parse_rss_xml(xml_text: str, *, source_name: str, default_country: str = "", default_city: str = "") -> list[RawPublicOpportunity]:
    """Safely parse RSS 2.0 or Atom XML while blocking DOCTYPE/ENTITY expansion attacks."""
    lower = xml_text.lower()
    if "<!doctype" in lower or "<!entity" in lower:
        raise PublicSourceError("Blocked unsafe XML containing DOCTYPE/ENTITY declarations.", status_code=400)

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise PublicSourceError("Feed did not return valid RSS/Atom XML.", status_code=502) from exc

    items: list[RawPublicOpportunity] = []
    # RSS 2.0 <item>
    for item in root.findall(".//item")[:40]:
        title = (item.findtext("title") or "").strip()
        link = _clean_url(item.findtext("link"))
        desc = (item.findtext("description") or "").strip()
        pub_date = _parse_datetime(item.findtext("pubDate"))
        if not title or not link:
            continue
        # Best-effort company extraction from "Company - Headline" or feed title; never fabricate!
        company_name = source_name
        if " - " in title:
            candidate = title.split(" - ", maxsplit=1)[0].strip()
            if 2 <= len(candidate) <= 80:
                company_name = candidate
        items.append(
            RawPublicOpportunity(
                company_name=company_name[:255],
                title=title[:300],
                description=desc,
                source_name=source_name[:150],
                source_type="rss_announcement",
                source_url=link,
                city=default_city,
                country=default_country,
                published_at=pub_date,
                tags=["rss"],
            )
        )

    # Atom <entry> fallback
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns)[:40]:
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            link_el = entry.find("atom:link", ns)
            link = _clean_url(link_el.get("href") if link_el is not None else None)
            desc = (
                entry.findtext("atom:summary", default="", namespaces=ns)
                or entry.findtext("atom:content", default="", namespaces=ns)
                or ""
            ).strip()
            pub_date = _parse_datetime(
                entry.findtext("atom:updated", default="", namespaces=ns)
                or entry.findtext("atom:published", default="", namespaces=ns)
            )
            if not title or not link:
                continue
            items.append(
                RawPublicOpportunity(
                    company_name=source_name[:255],
                    title=title[:300],
                    description=desc,
                    source_name=source_name[:150],
                    source_type="rss_announcement",
                    source_url=link,
                    city=default_city,
                    country=default_country,
                    published_at=pub_date,
                    tags=["atom"],
                )
            )

    return items


def _fetch_with_cache(
    session: Session,
    *,
    provider: str,
    url: str,
    use_cache: bool,
    client: httpx.Client | None,
    limiter: OutboundRateLimiter | None,
    expect_json: bool = True,
) -> tuple[Any, bool]:
    settings = get_settings()
    cache_key = hashlib.sha256(f"{provider}|{url}".encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    if use_cache:
        cached = session.get(HttpCache, cache_key)
        if cached is not None:
            expires = cached.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires > now:
                return cached.response_payload, True

    active_limiter = limiter or get_opportunities_limiter()
    try:
        active_limiter.acquire(block=False)
    except RateLimitExceededError as exc:
        raise PublicSourceError(str(exc), status_code=429) from exc

    headers = {"User-Agent": settings.opportunities_user_agent, "Accept": "application/json,application/xml,text/xml;q=0.9"}
    owns = client is None
    http_client = client or httpx.Client(timeout=settings.opportunities_timeout_seconds, follow_redirects=False)
    try:
        response = http_client.get(url, headers=headers)
    except httpx.TimeoutException as exc:
        raise PublicSourceError(f"{provider} timed out before responding.", status_code=504) from exc
    except httpx.RequestError as exc:
        raise PublicSourceError(f"Unable to reach {provider} public feed.", status_code=502) from exc
    finally:
        if owns:
            http_client.close()

    if response.status_code == 429:
        raise PublicSourceError(f"{provider} rate limited the request (HTTP 429).", status_code=429)
    if response.status_code != 200:
        raise PublicSourceError(f"{provider} returned HTTP {response.status_code}.", status_code=502)

    if len(response.content) > 3_000_000:
        raise PublicSourceError(f"{provider} response exceeded safe size limit.", status_code=502)

    if expect_json:
        try:
            payload: Any = response.json()
        except ValueError as exc:
            raise PublicSourceError(f"{provider} returned invalid JSON.", status_code=502) from exc
        cache_payload: dict[str, Any] = {"data": payload}
    else:
        payload = response.text
        cache_payload = {"xml": payload}

    expires_at = now + timedelta(hours=settings.opportunities_cache_ttl_hours)
    existing = session.get(HttpCache, cache_key)
    if existing is None:
        session.add(
            HttpCache(
                cache_key=cache_key,
                provider=provider,
                request_summary=url[:500],
                response_payload=cache_payload,
                fetched_at=now,
                expires_at=expires_at,
            )
        )
    else:
        existing.response_payload = cache_payload
        existing.fetched_at = now
        existing.expires_at = expires_at
    session.commit()
    return cache_payload, False


def _robots_allows_feed(url: str, *, client: httpx.Client | None = None) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        validate_public_url(robots_url)
        owns = client is None
        http_client = client or httpx.Client(timeout=6.0, follow_redirects=False)
        try:
            resp = http_client.get(robots_url, headers={"User-Agent": get_settings().opportunities_user_agent})
        finally:
            if owns:
                http_client.close()
        if resp.status_code != 200:
            return True
        rp = RobotFileParser()
        rp.parse(resp.text.splitlines())
        return rp.can_fetch(get_settings().opportunities_user_agent, url) and rp.can_fetch("*", url)
    except Exception:
        return True


def fetch_public_source(
    session: Session,
    source_key: str,
    *,
    use_cache: bool = True,
    client: httpx.Client | None = None,
    limiter: OutboundRateLimiter | None = None,
) -> tuple[list[RawPublicOpportunity], bool]:
    """Fetch and parse one of the pre-approved free public job APIs."""
    meta = next((s for s in SOURCE_CATALOG if s["key"] == source_key), None)
    if meta is None:
        raise PublicSourceError(f"Unknown public source '{source_key}'.", status_code=400)

    payload_wrap, from_cache = _fetch_with_cache(
        session,
        provider=source_key,
        url=meta["url"],
        use_cache=use_cache,
        client=client,
        limiter=limiter,
        expect_json=True,
    )
    data = payload_wrap.get("data") if isinstance(payload_wrap, dict) else payload_wrap

    if source_key == "remoteok":
        return parse_remoteok_payload(data), from_cache
    if source_key == "arbeitnow":
        return parse_arbeitnow_payload(data), from_cache
    if source_key == "remotive":
        return parse_remotive_payload(data), from_cache
    if source_key == "hn_hiring":
        return parse_hn_hiring_payload(data), from_cache
    return [], from_cache


def fetch_custom_rss_feed(
    session: Session,
    rss_url: str,
    *,
    use_cache: bool = True,
    default_country: str = "UAE",
    default_city: str = "Dubai",
    client: httpx.Client | None = None,
    limiter: OutboundRateLimiter | None = None,
) -> tuple[list[RawPublicOpportunity], bool]:
    """Safely fetch an SSRF-validated, robots-checked public RSS/Atom feed."""
    try:
        validated = validate_public_url(rss_url)
    except UnsafeUrlError as exc:
        raise PublicSourceError(str(exc), status_code=400) from exc

    if not _robots_allows_feed(validated.url, client=client):
        raise PublicSourceError("Feed robots.txt disallows automated access.", status_code=403)

    payload_wrap, from_cache = _fetch_with_cache(
        session,
        provider="custom_rss",
        url=validated.url,
        use_cache=use_cache,
        client=client,
        limiter=limiter,
        expect_json=False,
    )
    xml_text = str(payload_wrap.get("xml", "")) if isinstance(payload_wrap, dict) else ""
    source_label = urlparse(validated.url).hostname or "Public RSS Feed"
    return (
        parse_rss_xml(
            xml_text,
            source_name=source_label,
            default_country=default_country,
            default_city=default_city,
        ),
        from_cache,
    )
