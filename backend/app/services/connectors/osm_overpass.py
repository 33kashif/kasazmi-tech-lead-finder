"""OpenStreetMap & Overpass API business discovery connector (Phase 4).

Important policy & licensing notes:
- Uses free public Overpass infrastructure with strict rate limiting, timeouts,
  retries, and persistent SQLite caching (`http_cache`).
- Never accepts arbitrary user-controlled outbound URLs; strictly validates
  against the allowlisted Overpass endpoint configured in backend/.env.
- Never invents missing information — unavailable fields remain `None`.
- Always records OSM element IDs, official `openstreetmap.org` source URLs,
  and ODbL attribution (`© OpenStreetMap contributors`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import OutboundRateLimiter, RateLimitExceededError
from app.db.models import HttpCache

logger = logging.getLogger(__name__)

OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL)"
OSM_LICENSE_URL = "https://www.openstreetmap.org/copyright"

# Strict allowlist of public Overpass API hosts (prevents SSRF / arbitrary outbound requests).
ALLOWED_OVERPASS_HOSTS = frozenset(
    {
        "overpass-api.de",
        "overpass.kumi.systems",
        "overpass.openstreetmap.ru",
        "lz4.overpass-api.de",
        "z.overpass-api.de",
    }
)

_BASIC_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_NON_ALNUM_WS_RE = re.compile(r"[^a-zA-Z0-9\s]")

# Shared process-level limiter protecting community Overpass servers.
_overpass_limiter: OutboundRateLimiter | None = None


def get_overpass_limiter() -> OutboundRateLimiter:
    global _overpass_limiter
    if _overpass_limiter is None:
        settings = get_settings()
        _overpass_limiter = OutboundRateLimiter(
            min_interval_seconds=settings.overpass_min_interval_seconds,
            daily_max_requests=settings.overpass_daily_max_requests,
        )
    return _overpass_limiter


class OverpassServiceError(Exception):
    """Friendly, safe error raised when Overpass API calls fail or return malformed data."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class AreaPreset:
    """Curated geographic search area (avoids paid geocoding APIs)."""

    id: str
    label: str
    city: str
    country: str
    latitude: float
    longitude: float
    default_radius_km: float


# Initial target market: Dubai, UAE + helpful optional test areas.
AREA_PRESETS: list[AreaPreset] = [
    AreaPreset("dubai_business_bay", "Business Bay, Dubai", "Dubai", "UAE", 25.1865, 55.2644, 3.0),
    AreaPreset("dubai_downtown", "Downtown Dubai", "Dubai", "UAE", 25.1972, 55.2744, 2.5),
    AreaPreset("dubai_al_quoz", "Al Quoz Industrial, Dubai", "Dubai", "UAE", 25.1337, 55.2279, 4.0),
    AreaPreset("dubai_deira", "Deira, Dubai", "Dubai", "UAE", 25.2712, 55.3119, 3.5),
    AreaPreset("dubai_marina", "Dubai Marina & JLT", "Dubai", "UAE", 25.0772, 55.1404, 3.0),
    AreaPreset("dubai_center", "Dubai City Overview", "Dubai", "UAE", 25.2048, 55.2708, 6.0),
    AreaPreset("abu_dhabi_center", "Abu Dhabi Central", "Abu Dhabi", "UAE", 24.4539, 54.3773, 4.0),
    AreaPreset("sharjah_center", "Sharjah Central", "Sharjah", "UAE", 25.3463, 55.4209, 4.0),
]

INDUSTRY_DEFINITIONS: dict[str, dict[str, Any]] = {
    "security": {
        "label": "Security companies",
        "osm_selectors": (
            '["office"="security"]',
            '["craft"="security"]',
            '["company"="security"]',
            '["office"~"company|commercial"]["name"~"security|guard|patrol|surveillance|cctv",i]',
            '["company"]["name"~"security|guard|patrol|surveillance|cctv",i]',
        ),
        "keywords": ("security", "guard", "patrol", "surveillance", "cctv", "protection", "alarm"),
    },
    "cleaning": {
        "label": "Cleaning companies",
        "osm_selectors": (
            '["office"="cleaning"]',
            '["craft"="cleaning"]',
            '["shop"="cleaning"]',
            '["company"="cleaning"]',
            '["office"~"company|commercial"]["name"~"clean|laundry|janitor|sanitiz|maid",i]',
            '["company"]["name"~"clean|janitor|sanitiz|maid",i]',
        ),
        "keywords": ("clean", "janitor", "sanitiz", "maid", "housekeeping", "pest"),
    },
    "maintenance": {
        "label": "Maintenance companies",
        "osm_selectors": (
            '["office"="maintenance"]',
            '["craft"~"handyman|hvac|electrician|plumber|painter"]',
            '["service"="maintenance"]',
            '["office"~"company|commercial"]["name"~"maintenance|facilities|hvac|technical services|repair",i]',
            '["company"]["name"~"maintenance|facilities|hvac|technical services|repair",i]',
        ),
        "keywords": ("maintenance", "facilit", "hvac", "technical", "repair", "handyman", "electric", "plumb"),
    },
    "construction": {
        "label": "Construction companies",
        "osm_selectors": (
            '["office"="construction_company"]',
            '["office"="construction"]',
            '["craft"~"builder|roofer|scaffolder"]',
            '["industrial"="construction"]',
            '["company"="construction"]',
            '["office"~"company|commercial"]["name"~"construction|contracting|builders|civil|mep",i]',
            '["company"]["name"~"construction|contracting|builders|civil|mep",i]',
        ),
        "keywords": ("construction", "contract", "builder", "civil", "scaffold", "roof", "mep", "engineering"),
    },
    "real_estate": {
        "label": "Real estate companies",
        "osm_selectors": (
            '["office"="estate_agent"]',
            '["office"="property_management"]',
            '["office"="real_estate"]',
            '["shop"="estate_agent"]',
            '["office"~"company|commercial"]["name"~"real estate|realty|properties|property|broker",i]',
        ),
        "keywords": ("real estate", "realty", "propert", "estate", "broker", "leasing", "develop"),
    },
    "logistics": {
        "label": "Logistics companies",
        "osm_selectors": (
            '["office"="logistics"]',
            '["office"="moving_company"]',
            '["office"="courier"]',
            '["industrial"="logistics"]',
            '["company"="logistics"]',
            '["office"~"company|commercial"]["name"~"logistics|freight|cargo|shipping|courier|transport|mover",i]',
            '["company"]["name"~"logistics|freight|cargo|shipping|courier|transport",i]',
        ),
        "keywords": ("logistic", "freight", "cargo", "ship", "courier", "transport", "moving", "movers", "supply chain"),
    },
}


@dataclass(frozen=True)
class DiscoveredBusiness:
    """Normalized public business record parsed from a single OpenStreetMap element."""

    osm_id: str
    osm_url: str
    legal_name: str
    industry: str
    country: str
    city: str
    full_address: str | None
    latitude: float | None
    longitude: float | None
    website_url: str | None
    website_status: str
    public_phone: str | None
    public_contact_email: str | None
    raw_tags: dict[str, Any]
    business_description: str | None = None
    attribution_text: str = OSM_ATTRIBUTION


def validate_overpass_url(url: str) -> str:
    """Ensure backend only calls allowlisted HTTPS Overpass endpoints."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        raise OverpassServiceError(
            "Configured Overpass endpoint must use HTTPS.", status_code=500
        )
    if parsed.hostname.lower() not in ALLOWED_OVERPASS_HOSTS:
        raise OverpassServiceError(
            "Configured Overpass host is not in the permitted public server allowlist.",
            status_code=500,
        )
    return url.strip()


def build_overpass_query(
    *,
    latitude: float,
    longitude: float,
    radius_km: float,
    industries: list[str],
    business_name: str | None = None,
    timeout_seconds: int = 25,
    max_elements: int = 120,
) -> str:
    """Build a safe, bounded Overpass QL query using only allowlisted industry selectors."""
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        raise ValueError("Latitude/longitude out of valid range.")
    clamped_radius_m = int(round(max(0.5, min(15.0, radius_km)) * 1000))
    clamped_timeout = max(5, min(60, int(timeout_seconds)))
    clamped_limit = max(1, min(250, int(max_elements)))

    # Strict sanitization for optional business-name search (prevents Overpass QL / regex injection).
    safe_name = ""
    if business_name and business_name.strip():
        safe_name = _NON_ALNUM_WS_RE.sub(" ", business_name).strip()
        safe_name = re.sub(r"\s+", " ", safe_name)[:60]

    clauses: list[str] = []
    if safe_name:
        clauses.append(
            f'  nwr["name"~"{safe_name}",i](around:{clamped_radius_m},{latitude:.5f},{longitude:.5f});'
        )
    else:
        selected_keys = [k for k in industries if k in INDUSTRY_DEFINITIONS]
        if not selected_keys:
            selected_keys = list(INDUSTRY_DEFINITIONS.keys())

        # Deduplicate selector lines cleanly while preserving order.
        seen: set[str] = set()
        for key in selected_keys:
            for selector in INDUSTRY_DEFINITIONS[key]["osm_selectors"]:
                if selector not in seen:
                    seen.add(selector)
                    clauses.append(
                        f"  nwr{selector}(around:{clamped_radius_m},{latitude:.5f},{longitude:.5f});"
                    )

    joined = "\n".join(clauses)
    return (
        f"[out:json][timeout:{clamped_timeout}];\n"
        f"(\n{joined}\n);\n"
        f"out center tags {clamped_limit};"
    )


def _compute_cache_key(endpoint_url: str, query: str) -> str:
    raw = f"{endpoint_url}|{query}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _clean_http_url(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    candidate = raw.strip()
    if not candidate:
        return None
    if not candidate.startswith(("http://", "https://")):
        # Some OSM entries store bare domains like "example.ae" — normalize cautiously.
        if "." in candidate and " " not in candidate and ":" not in candidate:
            candidate = f"https://{candidate}"
        else:
            return None
    parsed = urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or "." not in parsed.netloc:
        return None
    return candidate[:1000]


def _clean_email(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    # OSM occasionally lists multiple emails separated by ';' — take the first valid one.
    for part in raw.split(";"):
        cleaned = part.strip().lower()
        if cleaned and _BASIC_EMAIL_RE.match(cleaned):
            return cleaned[:320]
    return None


def _clean_phone(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    first = raw.split(";")[0].strip()
    if len(first) < 5:
        return None
    return first[:50]


def _build_address(tags: dict[str, Any]) -> str | None:
    full = tags.get("addr:full")
    if isinstance(full, str) and full.strip():
        return full.strip()[:1000]

    parts: list[str] = []
    for key in (
        "addr:housenumber",
        "addr:street",
        "addr:neighbourhood",
        "addr:suburb",
        "addr:district",
        "addr:postcode",
    ):
        val = tags.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())

    return ", ".join(parts)[:1000] if parts else None


def _extract_coordinates(element: dict[str, Any]) -> tuple[float | None, float | None]:
    lat = element.get("lat")
    lon = element.get("lon")
    if lat is None or lon is None:
        center = element.get("center")
        if isinstance(center, dict):
            lat = center.get("lat")
            lon = center.get("lon")

    try:
        lat_f = float(lat) if lat is not None else None
        lon_f = float(lon) if lon is not None else None
    except (TypeError, ValueError):
        return None, None

    if lat_f is None or lon_f is None:
        return None, None
    if not (-90.0 <= lat_f <= 90.0 and -180.0 <= lon_f <= 180.0):
        return None, None
    return round(lat_f, 6), round(lon_f, 6)


def _classify_industry(tags: dict[str, Any], name: str, requested: list[str]) -> str:
    """Assign the best matching Phase 4 industry label using OSM tags then name keywords."""
    searchable_tags = " ".join(
        str(tags.get(k, "")).lower()
        for k in ("office", "craft", "shop", "industrial", "company", "service", "landuse")
    )
    name_clean = _NON_ALNUM_WS_RE.sub(" ", name.lower())
    candidates = [k for k in requested if k in INDUSTRY_DEFINITIONS] or list(INDUSTRY_DEFINITIONS)

    # First pass: exact tag matches
    for key in candidates:
        for kw in INDUSTRY_DEFINITIONS[key]["keywords"]:
            if kw in searchable_tags:
                return INDUSTRY_DEFINITIONS[key]["label"]

    # Second pass: name keyword matches
    for key in candidates:
        for kw in INDUSTRY_DEFINITIONS[key]["keywords"]:
            if kw in name_clean:
                return INDUSTRY_DEFINITIONS[key]["label"]

    # Fallback: preserve OSM's own tag transparently or single requested industry label.
    if len(candidates) == 1:
        return INDUSTRY_DEFINITIONS[candidates[0]]["label"]
    for key in ("office", "craft", "industrial", "company"):
        val = tags.get(key)
        if isinstance(val, str) and val.strip() and val.strip().lower() != "yes":
            return val.replace("_", " ").title()
    return "General Business (OSM)"


def parse_overpass_elements(
    payload: Any,
    *,
    default_city: str,
    default_country: str,
    requested_industries: list[str],
) -> list[DiscoveredBusiness]:
    """Safely parse raw Overpass JSON into normalized DiscoveredBusiness records."""
    if not isinstance(payload, dict):
        raise OverpassServiceError("Malformed Overpass API response (expected JSON object).")

    elements = payload.get("elements")
    if not isinstance(elements, list):
        raise OverpassServiceError("Malformed Overpass API response (missing elements list).")

    results: list[DiscoveredBusiness] = []
    seen_osm_ids: set[str] = set()

    for elem in elements:
        if not isinstance(elem, dict):
            continue
        elem_type = str(elem.get("type", "")).lower()
        elem_id = elem.get("id")
        if elem_type not in {"node", "way", "relation"} or not isinstance(elem_id, int):
            continue

        tags = elem.get("tags")
        if not isinstance(tags, dict):
            continue

        # Never invent a name for unnamed OSM elements.
        raw_name = tags.get("name:en") or tags.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            continue
        legal_name = raw_name.strip()[:255]

        osm_id = f"{elem_type}/{elem_id}"
        if osm_id in seen_osm_ids:
            continue
        seen_osm_ids.add(osm_id)

        lat, lon = _extract_coordinates(elem)
        website_url = _clean_http_url(
            tags.get("website") or tags.get("contact:website") or tags.get("url")
        )
        # Careful wording: missing tag in OSM does NOT prove the business lacks a website.
        website_status = "active" if website_url else "none_found"

        city = (
            str(tags.get("addr:city") or default_city).strip()[:120]
            if (tags.get("addr:city") or default_city)
            else ""
        )
        country = (
            str(tags.get("addr:country") or default_country).strip()[:100]
            if (tags.get("addr:country") or default_country)
            else ""
        )
        # Normalize common ISO country tag "AE" -> "UAE" when matching UAE searches.
        if country.upper() == "AE":
            country = "UAE"

        safe_tags = {
            k: str(v)[:200]
            for k, v in tags.items()
            if k in {
                "name",
                "name:en",
                "office",
                "company",
                "commercial",
                "industrial",
                "craft",
                "shop",
                "service",
                "website",
                "contact:website",
                "phone",
                "contact:phone",
                "email",
                "contact:email",
                "addr:street",
                "addr:city",
            }
        }

        results.append(
            DiscoveredBusiness(
                osm_id=osm_id,
                osm_url=f"https://www.openstreetmap.org/{osm_id}",
                legal_name=legal_name,
                industry=_classify_industry(tags, legal_name, requested_industries),
                country=country,
                city=city,
                full_address=_build_address(tags),
                latitude=lat,
                longitude=lon,
                website_url=website_url,
                website_status=website_status,
                public_phone=_clean_phone(
                    tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile")
                ),
                public_contact_email=_clean_email(
                    tags.get("email") or tags.get("contact:email")
                ),
                raw_tags=safe_tags,
                business_description=(
                    str(tags.get("description")).strip()[:500]
                    if isinstance(tags.get("description"), str) and tags.get("description").strip()
                    else None
                ),
            )
        )

    return results


def fetch_overpass_businesses(
    session: Session,
    *,
    latitude: float,
    longitude: float,
    radius_km: float,
    city: str,
    country: str,
    industries: list[str],
    business_name: str | None = None,
    use_cache: bool = True,
    max_elements: int = 120,
    http_client: httpx.Client | None = None,
    limiter: OutboundRateLimiter | None = None,
) -> tuple[list[DiscoveredBusiness], bool, str]:
    """Query Overpass API (with SQLite cache, rate limiting, retries) and return parsed results.

    Returns `(businesses, from_cache, query_summary)`.
    """
    settings = get_settings()
    endpoint = validate_overpass_url(settings.overpass_api_url)
    query = build_overpass_query(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        industries=industries,
        business_name=business_name,
        timeout_seconds=max(5, int(settings.overpass_timeout_seconds) - 5),
        max_elements=max_elements,
    )
    cache_key = _compute_cache_key(endpoint, query)
    name_part = f", name={business_name.strip()}" if business_name and business_name.strip() else ""
    summary = (
        f"city={city}, country={country}, lat={latitude:.4f}, lon={longitude:.4f}, "
        f"radius={radius_km:.1f}km, industries={','.join(sorted(industries))}{name_part}"
    )

    now = datetime.now(timezone.utc)
    if use_cache:
        cached = session.get(HttpCache, cache_key)
        if cached is not None:
            expires = cached.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires > now:
                businesses = parse_overpass_elements(
                    cached.response_payload,
                    default_city=city,
                    default_country=country,
                    requested_industries=industries,
                )
                return businesses, True, summary

    active_limiter = limiter or get_overpass_limiter()
    try:
        active_limiter.acquire(block=False)
    except RateLimitExceededError as exc:
        raise OverpassServiceError(str(exc), status_code=429) from exc

    headers = {
        "User-Agent": settings.osm_user_agent,
        "Accept": "application/json",
    }
    timeout = httpx.Timeout(settings.overpass_timeout_seconds, connect=10.0)
    max_retries = 2
    last_error: str = "Overpass API request failed."

    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=timeout, headers=headers)
    payload: Any = None

    try:
        for attempt in range(max_retries + 1):
            try:
                response = client.post(endpoint, data={"data": query}, headers=headers)
            except httpx.TimeoutException as exc:
                last_error = "Overpass API timed out. Try a smaller radius or retry shortly."
                logger.warning("Overpass timeout (attempt %d/%d): %s", attempt + 1, max_retries + 1, exc)
                if attempt < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise OverpassServiceError(last_error, status_code=504) from exc
            except httpx.RequestError as exc:
                last_error = "Unable to connect to the public Overpass API server."
                logger.warning("Overpass network error (attempt %d/%d): %s", attempt + 1, max_retries + 1, exc)
                if attempt < max_retries:
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise OverpassServiceError(last_error, status_code=502) from exc

            if response.status_code == 200:
                try:
                    payload = response.json()
                except ValueError as exc:
                    raise OverpassServiceError(
                        "Overpass API returned invalid non-JSON data.", status_code=502
                    ) from exc
                break

            if response.status_code == 429:
                raise OverpassServiceError(
                    "Overpass API rate limit reached (HTTP 429). Please wait before searching again.",
                    status_code=429,
                )

            if response.status_code in {502, 503, 504} and attempt < max_retries:
                last_error = f"Overpass server temporarily busy (HTTP {response.status_code})."
                time.sleep(0.5 * (2**attempt))
                continue

            if response.status_code == 400:
                raise OverpassServiceError(
                    "Overpass API rejected the query parameters.", status_code=400
                )

            raise OverpassServiceError(
                f"Overpass API returned HTTP {response.status_code}.", status_code=502
            )
    finally:
        if owns_client:
            client.close()

    # Validate before caching so malformed responses are never persisted.
    businesses = parse_overpass_elements(
        payload,
        default_city=city,
        default_country=country,
        requested_industries=industries,
    )

    expires_at = now + timedelta(hours=settings.overpass_cache_ttl_hours)
    existing_cache = session.get(HttpCache, cache_key)
    if existing_cache is None:
        session.add(
            HttpCache(
                cache_key=cache_key,
                provider="overpass",
                request_summary=summary[:500],
                response_payload=payload,
                fetched_at=now,
                expires_at=expires_at,
            )
        )
    else:
        existing_cache.response_payload = payload
        existing_cache.fetched_at = now
        existing_cache.expires_at = expires_at
    session.commit()

    return businesses, False, summary
