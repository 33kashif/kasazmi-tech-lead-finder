"""Optional Tavily Search API provider for real-world business discovery.

Security & zero-budget rules:
- Strictly backend-only: reads TAVILY_API_KEY from backend/.env, NEVER exposed to frontend.
- Optional: if TAVILY_API_KEY is unset, raises an explicit `TavilyNotConfiguredError`
  (NEVER silently substitutes mock data!).
- Uses SQLite `http_cache` to conserve free-tier search credits and respects daily soft caps.
- Never invents emails, phone numbers, or websites — records exact Tavily snippets & URLs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import OutboundRateLimiter, RateLimitExceededError
from app.db.models import HttpCache

_tavily_limiter: OutboundRateLimiter | None = None

_SKIP_DIRECTORY_DOMAINS = frozenset(
    {
        "linkedin.com",
        "facebook.com",
        "instagram.com",
        "twitter.com",
        "x.com",
        "youtube.com",
        "wikipedia.org",
        "reddit.com",
        "yelp.com",
        "yellowpages.ae",
        "yellowpages-uae.com",
        "dubizzle.com",
        "clutch.co",
        "glassdoor.com",
        "indeed.com",
        "naukrigulf.com",
        "zoominfo.com",
        "dnb.com",
    }
)


def get_tavily_limiter() -> OutboundRateLimiter:
    global _tavily_limiter
    if _tavily_limiter is None:
        settings = get_settings()
        _tavily_limiter = OutboundRateLimiter(
            min_interval_seconds=1.5,
            daily_max_requests=settings.tavily_daily_max_requests,
        )
    return _tavily_limiter


class TavilyServiceError(Exception):
    """User-facing error raised when Tavily is unconfigured or fails."""

    def __init__(self, message: str, *, status_code: int = 502, http_status: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.http_status = http_status


@dataclass(frozen=True)
class TavilyBusinessResult:
    """Real web discovery result from Tavily Search API."""

    company_name: str
    industry: str
    city: str
    country: str
    website_url: str | None
    source_url: str
    business_description: str | None
    snippet_source_title: str


def is_tavily_configured() -> bool:
    key = get_settings().tavily_api_key
    return bool(key and key.strip())


def _is_official_website_candidate(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return False
    return not any(host == d or host.endswith(f".{d}") for d in _SKIP_DIRECTORY_DOMAINS)


def _extract_company_name_from_title(title: str) -> str:
    cleaned = re.split(r"\s+[\|\-–—:]\s+", title.strip(), maxsplit=1)[0].strip()
    return (cleaned or title.strip())[:255]


def search_tavily_businesses(
    session: Session,
    *,
    query: str,
    industry: str,
    city: str = "Dubai",
    country: str = "UAE",
    max_results: int = 8,
    use_cache: bool = True,
    http_client: httpx.Client | None = None,
    limiter: OutboundRateLimiter | None = None,
) -> tuple[list[TavilyBusinessResult], bool, int]:
    """Run a real Tavily search; returns `(results, from_cache, http_status)`.

    Never falls back to mock records if unconfigured or failing.
    """
    settings = get_settings()
    api_key = (settings.tavily_api_key or "").strip()
    if not api_key:
        raise TavilyServiceError(
            "Tavily Search API is not configured. Add a free-tier TAVILY_API_KEY to backend/.env "
            "(never frontend/.env) and restart FastAPI. OpenStreetMap discovery still works without a key.",
            status_code=503,
            http_status=None,
        )

    cache_key = hashlib.sha256(f"tavily|{query.strip().lower()}|{max_results}".encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)
    if use_cache:
        cached = session.get(HttpCache, cache_key)
        if cached is not None:
            expires = cached.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires > now and isinstance(cached.response_payload, dict):
                raw_results = cached.response_payload.get("results", [])
                return (
                    _parse_tavily_results(raw_results, industry=industry, city=city, country=country),
                    True,
                    200,
                )

    active_limiter = limiter or get_tavily_limiter()
    try:
        active_limiter.acquire(block=False)
    except RateLimitExceededError as exc:
        raise TavilyServiceError(str(exc), status_code=429, http_status=429) from exc

    body = {
        "api_key": api_key,
        "query": query.strip()[:300],
        "search_depth": "basic",
        "max_results": max(1, min(15, max_results)),
        "include_answer": False,
    }

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=settings.tavily_timeout_seconds)
    try:
        resp = client.post(settings.tavily_base_url, json=body)
    except httpx.TimeoutException as exc:
        raise TavilyServiceError(
            "Tavily Search API timed out. Try a narrower query or retry shortly.",
            status_code=504,
            http_status=None,
        ) from exc
    except httpx.RequestError as exc:
        raise TavilyServiceError(
            f"Unable to reach Tavily Search API ({type(exc).__name__}). Check internet connectivity.",
            status_code=502,
            http_status=None,
        ) from exc
    finally:
        if owns_client:
            client.close()

    if resp.status_code in {401, 403}:
        raise TavilyServiceError(
            f"Tavily API rejected the key (HTTP {resp.status_code}). Verify TAVILY_API_KEY in backend/.env.",
            status_code=502,
            http_status=resp.status_code,
        )
    if resp.status_code == 429:
        raise TavilyServiceError(
            "Tavily free-tier rate/credit limit reached (HTTP 429). Wait or use OpenStreetMap results.",
            status_code=429,
            http_status=429,
        )
    if resp.status_code != 200:
        raise TavilyServiceError(
            f"Tavily Search API returned HTTP {resp.status_code}.",
            status_code=502,
            http_status=resp.status_code,
        )

    try:
        data: dict[str, Any] = resp.json()
    except ValueError as exc:
        raise TavilyServiceError("Tavily returned malformed JSON.", status_code=502, http_status=200) from exc

    raw_results = data.get("results") if isinstance(data, dict) else []
    if not isinstance(raw_results, list):
        raw_results = []

    expires_at = now + timedelta(hours=72)
    existing = session.get(HttpCache, cache_key)
    payload = {"results": raw_results, "query": query}
    if existing is None:
        session.add(
            HttpCache(
                cache_key=cache_key,
                provider="tavily_search",
                request_summary=query[:500],
                response_payload=payload,
                fetched_at=now,
                expires_at=expires_at,
            )
        )
    else:
        existing.response_payload = payload
        existing.fetched_at = now
        existing.expires_at = expires_at
    session.commit()

    return (
        _parse_tavily_results(raw_results, industry=industry, city=city, country=country),
        False,
        resp.status_code,
    )


def _parse_tavily_results(
    raw_results: list[Any],
    *,
    industry: str,
    city: str,
    country: str,
) -> list[TavilyBusinessResult]:
    parsed: list[TavilyBusinessResult] = []
    seen_urls: set[str] = set()
    for row in raw_results:
        if not isinstance(row, dict):
            continue
        url = str(row.get("url") or "").strip()
        title = str(row.get("title") or "").strip()
        content = str(row.get("content") or "").strip()
        if not url.startswith(("http://", "https://")) or not title or url in seen_urls:
            continue
        seen_urls.add(url)

        website_url: str | None = None
        if _is_official_website_candidate(url):
            p = urlparse(url)
            website_url = f"{p.scheme}://{p.netloc}"

        parsed.append(
            TavilyBusinessResult(
                company_name=_extract_company_name_from_title(title),
                industry=industry,
                city=city,
                country=country,
                website_url=website_url,
                source_url=url[:1000],
                business_description=content[:500] if content else None,
                snippet_source_title=title[:200],
            )
        )
    return parsed
