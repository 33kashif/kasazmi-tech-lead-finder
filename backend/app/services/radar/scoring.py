"""Pure-Python deterministic Opportunity Radar scoring engine (no API, DB, or AI needed).

Every company receives a transparent 0-100 score computed from active signals:
    effective_points = base_points * confidence_factor * freshness_factor

Category totals are capped so no single noisy category hijacks the ranking:
    - hiring_dev:         max 30 pts
    - no_website:         max 25 pts
    - outdated_website:   max 25 pts
    - newly_established:  max 15 pts
    - growth_signal:      max 15 pts

Final score = clamp(round(sum_of_capped_categories), 0, 100)
Priority tiers: Hot (80-100), Warm (55-79), Watch (0-54)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

SCORING_VERSION = "v1"
ANALYSIS_ENGINE = "deterministic-rules"

PriorityTier = Literal["hot", "warm", "watch"]

CATEGORY_CAPS: dict[str, int] = {
    "hiring_dev": 30,
    "no_website": 25,
    "outdated_website": 25,
    "newly_established": 15,
    "growth_signal": 15,
}

CATEGORY_LABELS: dict[str, str] = {
    "hiring_dev": "Publicly Hiring Web Developers",
    "no_website": "No Official Website Found",
    "outdated_website": "Outdated or Problematic Website",
    "newly_established": "Newly Established Company",
    "growth_signal": "Growth or Expansion Signals",
}

CATEGORY_SERVICES: dict[str, str] = {
    "hiring_dev": "Dedicated web development & agency delivery support",
    "no_website": "Starter business website, local SEO & lead capture setup",
    "outdated_website": "Website redesign, performance, SSL & mobile overhaul",
    "newly_established": "Brand launch website, domain setup & MVP web app",
    "growth_signal": "Scalable booking/ecommerce platform & workflow automation",
}

# (max_age_days, freshness_multiplier) evaluated from newest to oldest.
_FRESHNESS_SCHEDULES: dict[str, tuple[tuple[int, float], ...]] = {
    "hiring_dev": ((7, 1.0), (30, 0.85), (60, 0.55), (90, 0.30)),
    "growth_signal": ((14, 1.0), (45, 0.85), (90, 0.60), (180, 0.35)),
    "outdated_website": ((30, 1.0), (90, 0.80), (180, 0.55)),
    "no_website": ((60, 1.0), (180, 0.80)),
    "newly_established": ((90, 1.0), (180, 0.80), (365, 0.50)),
}

_FRESHNESS_FLOOR: dict[str, float] = {
    "hiring_dev": 0.20,
    "growth_signal": 0.20,
    "outdated_website": 0.35,
    "no_website": 0.55,
    "newly_established": 0.20,
}


@dataclass(frozen=True)
class SignalInput:
    """Framework-agnostic signal data passed into the scoring engine."""

    signal_code: str
    category: str
    title: str
    base_points: float
    confidence: float
    detected_at: datetime
    source_url: str
    evidence_summary: str | None = None
    expires_at: datetime | None = None
    is_active: bool = True
    is_verified: bool = True
    is_mock: bool = False


@dataclass(frozen=True)
class EvaluatedSignal:
    """Transparent scoring breakdown for a single evaluated signal."""

    signal_code: str
    category: str
    title: str
    evidence_summary: str | None
    source_url: str
    base_points: float
    confidence: float
    age_days: int
    freshness_factor: float
    expired: bool
    is_verified: bool
    effective_points: float
    detected_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "signal_code": self.signal_code,
            "category": self.category,
            "title": self.title,
            "evidence_summary": self.evidence_summary,
            "source_url": self.source_url,
            "base_points": self.base_points,
            "confidence": self.confidence,
            "age_days": self.age_days,
            "freshness_factor": self.freshness_factor,
            "expired": self.expired,
            "is_verified": self.is_verified,
            "effective_points": self.effective_points,
            "detected_at": self.detected_at,
        }


@dataclass(frozen=True)
class ScoreResult:
    """Complete explainable Opportunity Radar score output for one company."""

    total_score: int
    raw_capped_sum: float
    priority_tier: PriorityTier
    category_breakdown: dict[str, Any]
    summary_text: str
    recommended_service: str
    scoring_version: str = SCORING_VERSION
    analysis_engine: str = ANALYSIS_ENGINE
    evaluated_signals: list[EvaluatedSignal] = field(default_factory=list)


def _ensure_utc(value: datetime) -> datetime:
    """Treat naive timestamps as UTC so date math never throws TypeError."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def clamp_confidence(confidence: float) -> float:
    """Clamp confidence factor strictly into [0.0, 1.0]."""
    return round(max(0.0, min(1.0, float(confidence))), 2)


def compute_freshness_factor(
    detected_at: datetime,
    category: str,
    *,
    expires_at: datetime | None = None,
    reference_time: datetime | None = None,
) -> tuple[float, int, bool]:
    """Return (freshness_multiplier, age_days, is_expired) for a signal."""
    ref = _ensure_utc(reference_time or datetime.now(timezone.utc))
    detected = _ensure_utc(detected_at)

    age_days = max(0, (ref - detected).days)

    if expires_at is not None and ref > _ensure_utc(expires_at):
        return 0.0, age_days, True

    schedule = _FRESHNESS_SCHEDULES.get(category, ((30, 1.0), (90, 0.7), (180, 0.4)))
    for max_days, factor in schedule:
        if age_days <= max_days:
            return factor, age_days, False

    return _FRESHNESS_FLOOR.get(category, 0.25), age_days, False


def classify_priority(score: int) -> PriorityTier:
    """Map final 0-100 score to Hot (80-100), Warm (55-79), or Watch (0-54)."""
    if score >= 80:
        return "hot"
    if score >= 55:
        return "warm"
    return "watch"


def build_opportunity_summary(
    company_name: str,
    total_score: int,
    priority_tier: PriorityTier,
    category_totals: dict[str, dict[str, Any]],
    active_count: int,
    expired_count: int,
    unverified_count: int = 0,
) -> tuple[str, str]:
    """Generate a deterministic, fact-grounded plain-English brief and service recommendation."""
    ranked_categories = sorted(
        (
            (cat, data["points"])
            for cat, data in category_totals.items()
            if data["points"] > 0
        ),
        key=lambda item: item[1],
        reverse=True,
    )

    if not ranked_categories:
        summary = (
            f"{company_name} currently has no verified scoring signals "
            f"(score {total_score}/100, {priority_tier.upper()} tier)."
        )
        if unverified_count:
            summary += (
                f" {unverified_count} unverified signal(s) earned 0 points pending verification "
                "— insufficient evidence to confirm a sales opportunity."
            )
        if expired_count:
            summary += f" {expired_count} older signal(s) have expired."
        return summary, "Verify public presence before outreach"

    top_parts = [
        f"{CATEGORY_LABELS[cat]} ({pts:g}/{CATEGORY_CAPS[cat]} pts)"
        for cat, pts in ranked_categories[:2]
    ]
    top_category = ranked_categories[0][0]
    recommended_service = CATEGORY_SERVICES.get(top_category, "Discovery consultation & web audit")

    tier_label = priority_tier.upper()
    summary = (
        f"{company_name} scores {total_score}/100 ({tier_label}) from {active_count} active "
        f"signal(s). Strongest drivers: {' and '.join(top_parts)}."
    )
    if unverified_count:
        summary += f" Note: {unverified_count} unverified signal(s) excluded (0 pts)."
    if expired_count:
        summary += f" Note: {expired_count} expired signal(s) contributed 0 points."
    return summary, recommended_service


def calculate_opportunity_score(
    company_name: str,
    signals: list[SignalInput],
    *,
    reference_time: datetime | None = None,
) -> ScoreResult:
    """Compute a transparent, capped 0-100 Opportunity Radar score from signal inputs."""
    ref = _ensure_utc(reference_time or datetime.now(timezone.utc))

    category_totals: dict[str, dict[str, Any]] = {
        category: {
            "label": CATEGORY_LABELS[category],
            "cap": cap,
            "uncapped_points": 0.0,
            "points": 0.0,
            "capped_out": False,
            "signal_count": 0,
        }
        for category, cap in CATEGORY_CAPS.items()
    }

    evaluated: list[EvaluatedSignal] = []
    active_count = 0
    expired_count = 0
    unverified_count = 0

    for sig in signals:
        if sig.category not in CATEGORY_CAPS or not sig.is_active:
            continue

        base_points = max(0.0, float(sig.base_points))
        confidence = clamp_confidence(sig.confidence)
        freshness, age_days, expired = compute_freshness_factor(
            sig.detected_at,
            sig.category,
            expires_at=sig.expires_at,
            reference_time=ref,
        )

        # Unverified REAL signals never award points (incomplete OSM data must not inflate scores).
        counts_toward_score = sig.is_verified or sig.is_mock
        effective = (
            round(base_points * confidence * freshness, 2)
            if counts_toward_score
            else 0.0
        )

        if expired:
            expired_count += 1
        elif not counts_toward_score:
            unverified_count += 1
        else:
            active_count += 1

        bucket = category_totals[sig.category]
        bucket["uncapped_points"] = round(bucket["uncapped_points"] + effective, 2)
        bucket["signal_count"] += 1

        evaluated.append(
            EvaluatedSignal(
                signal_code=sig.signal_code,
                category=sig.category,
                title=sig.title,
                evidence_summary=sig.evidence_summary,
                source_url=sig.source_url,
                base_points=round(base_points, 2),
                confidence=confidence,
                age_days=age_days,
                freshness_factor=freshness,
                expired=expired,
                is_verified=sig.is_verified or sig.is_mock,
                effective_points=effective,
                detected_at=_ensure_utc(sig.detected_at).isoformat(),
            )
        )

    raw_capped_sum = 0.0
    for category, cap in CATEGORY_CAPS.items():
        bucket = category_totals[category]
        capped_pts = round(min(float(cap), bucket["uncapped_points"]), 2)
        bucket["points"] = capped_pts
        bucket["capped_out"] = bucket["uncapped_points"] > cap
        raw_capped_sum += capped_pts

    raw_capped_sum = round(raw_capped_sum, 2)
    total_score = max(0, min(100, int(round(raw_capped_sum))))
    priority_tier = classify_priority(total_score)

    evaluated.sort(
        key=lambda item: (item.expired, not item.is_verified, -item.effective_points, item.age_days)
    )

    summary_text, recommended_service = build_opportunity_summary(
        company_name=company_name,
        total_score=total_score,
        priority_tier=priority_tier,
        category_totals=category_totals,
        active_count=active_count,
        expired_count=expired_count,
        unverified_count=unverified_count,
    )

    category_breakdown = {
        "formula": "effective_points = base_points * confidence * freshness_factor; capped per category; clamped to 0-100",
        "raw_capped_sum": raw_capped_sum,
        "categories": category_totals,
        "signals": [item.to_dict() for item in evaluated],
    }

    return ScoreResult(
        total_score=total_score,
        raw_capped_sum=raw_capped_sum,
        priority_tier=priority_tier,
        category_breakdown=category_breakdown,
        summary_text=summary_text,
        recommended_service=recommended_service,
        scoring_version=SCORING_VERSION,
        analysis_engine=ANALYSIS_ENGINE,
        evaluated_signals=evaluated,
    )
