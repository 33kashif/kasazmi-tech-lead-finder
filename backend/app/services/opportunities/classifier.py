"""Pure-Python deterministic opportunity classifier across 7 required categories.

Key honesty rules:
- Never invents vacancies or project needs.
- Never awards Opportunity Radar points for ordinary business news without
  explicit digital-service demand evidence.
- Marks vacancies older than `max_age_days` as `expired` (`contributes_to_score = False`).
- Clearly distinguishes `confirmed_evidence` from `inferred_opportunity`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Literal

OpportunityType = Literal[
    "developer_hiring",
    "website_development",
    "software_development",
    "website_redesign",
    "ecommerce_development",
    "business_expansion",
    "technology_modernization",
]

OPPORTUNITY_LABELS: dict[str, str] = {
    "developer_hiring": "Developer Hiring",
    "website_development": "Website Development Demand",
    "software_development": "Software Development Demand",
    "website_redesign": "Website Redesign Demand",
    "ecommerce_development": "E-commerce Development Demand",
    "business_expansion": "Business Expansion",
    "technology_modernization": "Technology Modernization",
}

_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "website_redesign": (
        "website redesign",
        "site redesign",
        "relaunch website",
        "refresh website",
        "revamp website",
        "website overhaul",
        "rebrand website",
        "redesign our site",
        "redesign their website",
    ),
    "ecommerce_development": (
        "e-commerce",
        "ecommerce",
        "online store",
        "shopify",
        "woocommerce",
        "magento",
        "checkout flow",
        "online storefront",
    ),
    "website_development": (
        "website development",
        "build a website",
        "new website",
        "corporate website",
        "web portal",
        "landing page",
        "cms website",
        "rfp website",
        "website tender",
        "web design project",
    ),
    "software_development": (
        "software development",
        "custom software",
        "web application",
        "saas platform",
        "mobile app development",
        "mobile application",
        "internal portal",
        "erp implementation",
        "crm system",
        "api development",
        "it tender",
    ),
    "technology_modernization": (
        "legacy migration",
        "cloud migration",
        "modernization",
        "modernisation",
        "digital transformation",
        "performance optimization",
        "platform upgrade",
        "replatform",
        "technical debt",
    ),
    "developer_hiring": (
        "web developer",
        "frontend",
        "front-end",
        "backend",
        "back-end",
        "full-stack",
        "fullstack",
        "react",
        "next.js",
        "nextjs",
        "wordpress",
        "software engineer",
        "ui/ux",
        "ui designer",
        "ux designer",
        "fastapi",
        "node.js",
        "typescript",
        "laravel",
        "django",
        "python developer",
        "javascript developer",
        "php developer",
    ),
    "business_expansion": (
        "new branch",
        "new office",
        "opening in",
        "expanding into",
        "business expansion",
        "expand into",
        "series a",
        "series b",
        "seed round",
        "funding",
        "product launch",
        "new market",
        "hiring surge",
    ),
}

_DIGITAL_DEMAND_CLUES = (
    "website",
    "web app",
    "web platform",
    "online store",
    "e-commerce",
    "ecommerce",
    "mobile app",
    "software",
    "developer",
    "engineer",
    "portal",
    "digital platform",
    "ui/ux",
    "shopify",
    "react",
)

# Check specific digital project intents BEFORE general hiring/expansion.
_CLASSIFICATION_PRIORITY: tuple[str, ...] = (
    "website_redesign",
    "ecommerce_development",
    "website_development",
    "software_development",
    "technology_modernization",
    "developer_hiring",
    "business_expansion",
)


@dataclass(frozen=True)
class ClassifiedOpportunity:
    """Result of deterministically classifying a single public record."""

    opportunity_type: OpportunityType
    radar_category: str | None
    contributes_to_score: bool
    base_points: float
    confidence_level: Literal["high", "medium", "low"]
    confidence_score: float
    verification_status: Literal["confirmed_evidence", "inferred_opportunity", "unverified", "expired"]
    classification_reason: str
    evidence_excerpt: str
    short_description: str
    expires_at: datetime | None


def strip_html(raw: str | None, *, max_chars: int = 360) -> str:
    """Remove HTML tags and collapse whitespace cleanly for short evidence excerpts."""
    if not raw:
        return ""
    cleaned = _TAG_STRIP_RE.sub(" ", raw)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    if len(cleaned) > max_chars:
        return cleaned[: max_chars - 3].rstrip() + "..."
    return cleaned


def _find_matched_keywords(text_lower: str, keywords: tuple[str, ...]) -> list[str]:
    hits: list[str] = []
    for kw in keywords:
        if kw in text_lower:
            hits.append(kw)
    return hits


def classify_public_item(
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    source_type: str = "job_feed",
    published_at: datetime | None = None,
    reference_time: datetime | None = None,
    max_age_days: int = 45,
) -> ClassifiedOpportunity | None:
    """Classify a public job post, announcement, or RSS item — returns None if irrelevant."""
    ref = reference_time or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    tags_text = " ".join(tags or [])
    clean_title = strip_html(title, max_chars=240)
    clean_desc = strip_html(description, max_chars=400)
    combined_lower = f"{clean_title} {clean_desc} {tags_text}".lower()

    matched_category: str | None = None
    matched_hits: list[str] = []

    for category in _CLASSIFICATION_PRIORITY:
        hits = _find_matched_keywords(combined_lower, _CATEGORY_KEYWORDS[category])
        if hits:
            matched_category = category
            matched_hits = hits
            break

    if matched_category is None:
        return None

    # Check vacancy/announcement freshness so old listings never look current.
    is_expired = False
    expires_at: datetime | None = None
    if published_at is not None:
        pub_utc = published_at.replace(tzinfo=timezone.utc) if published_at.tzinfo is None else published_at.astimezone(timezone.utc)
        if source_type in {"job_feed", "career_page", "tender_feed"}:
            expires_at = pub_utc + timedelta(days=max_age_days)
            if ref > expires_at:
                is_expired = True
        else:
            expires_at = pub_utc + timedelta(days=max(90, max_age_days * 2))
            if ref > expires_at:
                is_expired = True

    excerpt_source = clean_desc if clean_desc else clean_title
    evidence_excerpt = excerpt_source[:340]
    short_desc = f"{OPPORTUNITY_LABELS[matched_category]}: {clean_title}"[:280]
    hits_preview = ", ".join(matched_hits[:4])

    # Determine Radar category & scoring eligibility strictly from evidence strength.
    digital_hits = [kw for kw in _DIGITAL_DEMAND_CLUES if kw in combined_lower]

    if is_expired:
        return ClassifiedOpportunity(
            opportunity_type=matched_category,  # type: ignore[arg-type]
            radar_category=None,
            contributes_to_score=False,
            base_points=0.0,
            confidence_level="low",
            confidence_score=0.35,
            verification_status="expired",
            classification_reason=(
                f"Matched {OPPORTUNITY_LABELS[matched_category]} (keywords: {hits_preview}), "
                f"but publication date is older than {max_age_days} days — treated as expired (0 pts)."
            ),
            evidence_excerpt=evidence_excerpt,
            short_description=short_desc,
            expires_at=expires_at,
        )

    if matched_category == "developer_hiring":
        conf_score = 0.90 if len(matched_hits) >= 2 or source_type == "job_feed" else 0.78
        conf_level = "high" if conf_score >= 0.85 else "medium"
        return ClassifiedOpportunity(
            opportunity_type="developer_hiring",
            radar_category="hiring_dev",
            contributes_to_score=True,
            base_points=26.0 if conf_level == "high" else 22.0,
            confidence_level=conf_level,
            confidence_score=conf_score,
            verification_status="confirmed_evidence",
            classification_reason=(
                f"Public hiring listing explicitly matched developer keywords ({hits_preview}). "
                "Counted under Developer Hiring (hiring_dev) with freshness decay."
            ),
            evidence_excerpt=evidence_excerpt,
            short_description=short_desc,
            expires_at=expires_at,
        )

    if matched_category in {
        "website_redesign",
        "ecommerce_development",
        "website_development",
        "software_development",
        "technology_modernization",
    }:
        is_explicit_project = source_type in {"tender_feed", "job_feed"} or len(matched_hits) >= 2
        conf_score = 0.88 if is_explicit_project else 0.70
        conf_level = "high" if conf_score >= 0.85 else "medium"
        radar_cat = "hiring_dev" if source_type in {"tender_feed", "job_feed"} else "growth_signal"
        base_pts = 24.0 if radar_cat == "hiring_dev" else 13.0
        return ClassifiedOpportunity(
            opportunity_type=matched_category,  # type: ignore[arg-type]
            radar_category=radar_cat,
            contributes_to_score=True,
            base_points=base_pts,
            confidence_level=conf_level,
            confidence_score=conf_score,
            verification_status="confirmed_evidence" if is_explicit_project else "inferred_opportunity",
            classification_reason=(
                f"Matched {OPPORTUNITY_LABELS[matched_category]} keywords ({hits_preview}). "
                f"Mapped to Radar category '{radar_cat}' based on explicit digital-service wording."
            ),
            evidence_excerpt=evidence_excerpt,
            short_description=short_desc,
            expires_at=expires_at,
        )

    # business_expansion: STRICT RULE — never award points unless digital-service demand is also evidenced!
    has_digital_tie = bool(digital_hits)
    if has_digital_tie:
        return ClassifiedOpportunity(
            opportunity_type="business_expansion",
            radar_category="growth_signal",
            contributes_to_score=True,
            base_points=12.0,
            confidence_level="medium",
            confidence_score=0.68,
            verification_status="inferred_opportunity",
            classification_reason=(
                f"Expansion signal ({hits_preview}) also references digital demand "
                f"({', '.join(digital_hits[:3])}). Awarded modest growth_signal weight (inferred)."
            ),
            evidence_excerpt=evidence_excerpt,
            short_description=short_desc,
            expires_at=expires_at,
        )

    return ClassifiedOpportunity(
        opportunity_type="business_expansion",
        radar_category=None,
        contributes_to_score=False,
        base_points=0.0,
        confidence_level="low",
        confidence_score=0.45,
        verification_status="inferred_opportunity",
        classification_reason=(
            f"Ordinary business expansion news ({hits_preview}) without explicit digital-service "
            "demand evidence — stored for awareness with 0 Opportunity Radar points."
        ),
        evidence_excerpt=evidence_excerpt,
        short_description=short_desc,
        expires_at=expires_at,
    )
