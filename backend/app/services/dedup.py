"""Conservative, explainable duplicate company detection (pure Python).

Designed to surface likely duplicates with clear reasons WITHOUT accidentally
merging unrelated businesses that only share a city or common word.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from math import asin, cos, radians, sin, sqrt
import re
from typing import Literal

from app.db.repositories.company_repo import extract_domain, normalize_company_name

_LEGAL_SUFFIXES = frozenset(
    {
        "inc",
        "incorporated",
        "llc",
        "llp",
        "ltd",
        "limited",
        "pvt",
        "private",
        "corp",
        "corporation",
        "co",
        "company",
        "plc",
        "gmbh",
    }
)

# Shared hosting/social domains must NOT cause two unrelated businesses to look like duplicates.
_SHARED_DOMAINS = frozenset(
    {
        "facebook.com",
        "instagram.com",
        "linkedin.com",
        "twitter.com",
        "x.com",
        "youtube.com",
        "linktr.ee",
        "sites.google.com",
        "blogspot.com",
        "wordpress.com",
        "wixsite.com",
        "github.io",
        "notion.site",
    }
)

_DIGITS_RE = re.compile(r"\D+")

RecommendedAction = Literal["merge_candidate", "review_possible"]


@dataclass(frozen=True)
class CompanyFingerprint:
    """Minimal immutable representation used for duplicate comparisons."""

    id: str
    legal_name: str
    country: str = ""
    city: str = ""
    website_url: str | None = None
    website_domain: str | None = None
    public_phone: str | None = None
    osm_id: str | None = None
    registry_number: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    is_mock: bool = False


@dataclass(frozen=True)
class DuplicateMatch:
    """Explainable duplicate pair surfaced for human review."""

    company_a_id: str
    company_a_name: str
    company_b_id: str
    company_b_name: str
    confidence: float
    match_type: str
    recommended_action: RecommendedAction
    reasons: list[str]
    is_mock_pair: bool


def strip_legal_suffixes(name: str) -> str:
    """Remove common corporate suffixes while keeping short meaningful names intact."""
    tokens = normalize_company_name(name).split()
    filtered = [tok for tok in tokens if tok not in _LEGAL_SUFFIXES]
    return " ".join(filtered) if filtered else " ".join(tokens)


def normalize_phone(phone: str | None) -> str | None:
    """Return canonical numeric phone digits, ignoring junk strings shorter than 7 digits."""
    if not phone:
        return None
    digits = _DIGITS_RE.sub("", phone)
    if len(digits) < 7:
        return None
    # Keep last 10 digits when longer country codes are included so +91 / 0 prefixes match cleanly.
    return digits[-10:] if len(digits) > 10 else digits


def _is_meaningful_domain(domain: str | None) -> bool:
    if not domain:
        return False
    lower = domain.lower().strip()
    if lower in _SHARED_DOMAINS:
        return False
    return not any(lower.endswith(f".{shared}") for shared in _SHARED_DOMAINS)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two coordinates in kilometers."""
    r_km = 6371.0
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 2 * r_km * asin(sqrt(a))


def evaluate_duplicate_pair(a: CompanyFingerprint, b: CompanyFingerprint) -> DuplicateMatch | None:
    """Return an explainable DuplicateMatch if two companies look like duplicates, else None."""
    if a.id == b.id:
        return None

    reasons: list[str] = []
    scores: list[tuple[float, str]] = []

    norm_a = normalize_company_name(a.legal_name)
    norm_b = normalize_company_name(b.legal_name)
    core_a = strip_legal_suffixes(a.legal_name)
    core_b = strip_legal_suffixes(b.legal_name)
    name_ratio = SequenceMatcher(None, core_a, core_b).ratio() if core_a and core_b else 0.0

    same_country = bool(a.country and b.country and a.country.strip().lower() == b.country.strip().lower())
    same_city = bool(a.city and b.city and a.city.strip().lower() == b.city.strip().lower())
    same_location = same_country and same_city

    close_distance_km: float | None = None
    if None not in (a.latitude, a.longitude, b.latitude, b.longitude):
        close_distance_km = haversine_km(a.latitude, a.longitude, b.latitude, b.longitude)

    # 1. Exact OpenStreetMap element ID
    if a.osm_id and b.osm_id and a.osm_id.strip().lower() == b.osm_id.strip().lower():
        reasons.append(f"Exact OpenStreetMap ID match ({a.osm_id.strip()}).")
        scores.append((1.0, "exact_osm_id"))

    # 2. Exact Registry number in same country
    if (
        same_country
        and a.registry_number
        and b.registry_number
        and a.registry_number.strip().lower() == b.registry_number.strip().lower()
    ):
        reasons.append(
            f"Exact registry number match ({a.registry_number.strip()}) in {a.country}."
        )
        scores.append((0.99, "exact_registry_number"))

    # 3. Exact non-shared website domain
    dom_a = (a.website_domain or extract_domain(a.website_url) or "").lower()
    dom_b = (b.website_domain or extract_domain(b.website_url) or "").lower()
    if dom_a and dom_b and dom_a == dom_b and _is_meaningful_domain(dom_a):
        reasons.append(f"Identical official website domain ({dom_a}).")
        scores.append((0.95, "exact_domain"))

    # 4. Matching phone number (guarded by location OR partial name similarity to avoid franchise false merges)
    phone_a = normalize_phone(a.public_phone)
    phone_b = normalize_phone(b.public_phone)
    if phone_a and phone_b and phone_a == phone_b:
        if same_location or name_ratio >= 0.45:
            reasons.append(f"Matching public phone number (ending in {phone_a[-4:]}).")
            scores.append((0.88, "phone_match"))

    # 5. Exact normalized name (after legal suffixes stripped) in same city/country
    if core_a and core_b and core_a == core_b and same_location:
        if norm_a == norm_b:
            reasons.append(f"Identical normalized name and location ({a.city}, {a.country}).")
        else:
            reasons.append(
                f"Same core name after removing legal suffixes ('{core_a}') in {a.city}, {a.country}."
            )
        scores.append((0.92, "exact_name_location"))

    # 6. High fuzzy name similarity strictly bounded by same location or <= 0.5 km proximity
    elif name_ratio >= 0.86 and (
        same_location or (close_distance_km is not None and close_distance_km <= 0.5)
    ):
        pct = int(round(name_ratio * 100))
        if close_distance_km is not None and close_distance_km <= 0.5:
            reasons.append(
                f"Very similar names ({pct}% match) within {close_distance_km:.2f} km."
            )
        else:
            reasons.append(
                f"Very similar names ({pct}% match) in the same city ({a.city}, {a.country})."
            )
        scores.append((round(name_ratio, 2), "fuzzy_name_location"))

    if not scores:
        return None

    # Sort descending by confidence so the strongest signal becomes match_type.
    scores.sort(key=lambda item: item[0], reverse=True)
    best_confidence, best_type = scores[0]
    recommended_action: RecommendedAction = (
        "merge_candidate" if best_confidence >= 0.90 else "review_possible"
    )

    return DuplicateMatch(
        company_a_id=a.id,
        company_a_name=a.legal_name,
        company_b_id=b.id,
        company_b_name=b.legal_name,
        confidence=best_confidence,
        match_type=best_type,
        recommended_action=recommended_action,
        reasons=reasons,
        is_mock_pair=a.is_mock or b.is_mock,
    )


def find_duplicate_pairs(companies: list[CompanyFingerprint]) -> list[DuplicateMatch]:
    """Compare all unique company pairs and return explainable duplicate candidates."""
    matches: list[DuplicateMatch] = []
    count = len(companies)
    for i in range(count):
        for j in range(i + 1, count):
            match = evaluate_duplicate_pair(companies[i], companies[j])
            if match is not None:
                matches.append(match)

    matches.sort(key=lambda item: (-item.confidence, item.company_a_name.lower()))
    return matches
