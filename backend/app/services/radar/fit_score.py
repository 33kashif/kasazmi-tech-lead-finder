"""Explainable 0-100 Opportunity Fit Score engine (Real-World Customer Discovery).

Exact weighted buckets (max 100 pts total):
- No official website found (checked sources): max 25 pts
- Serious website problems (confirmed audit):  max 20 pts
- Verified new business:                       max 15 pts
- Public hiring or expansion evidence:         max 15 pts
- Target industry relevance (Dubai focus):     max 10 pts
- Public contact information available:        max  5 pts
- Evidence freshness and reliability:          max 10 pts

IMPORTANT: This is a transparent lead-priority score, NOT a guaranteed probability
of winning a customer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

TARGET_INDUSTRIES = frozenset(
    {
        "security",
        "cleaning",
        "maintenance",
        "construction",
        "real estate",
        "real_estate",
        "logistics",
    }
)

FIT_SCORE_DISCLAIMER = (
    "Lead-priority score (0–100), NOT a guaranteed probability of acquiring a customer."
)


@dataclass(frozen=True)
class FitScoreBucket:
    key: str
    label: str
    points: int
    max_points: int
    evidence: str
    source_urls: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class FitScoreBreakdown:
    total_score: int
    priority_label: str  # 'High Priority' | 'Medium Priority' | 'Low Priority'
    disclaimer: str
    buckets: list[FitScoreBucket]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_score": self.total_score,
            "priority_label": self.priority_label,
            "disclaimer": self.disclaimer,
            "buckets": [
                {
                    "key": b.key,
                    "label": b.label,
                    "points": b.points,
                    "max_points": b.max_points,
                    "evidence": b.evidence,
                    "source_urls": b.source_urls,
                }
                for b in self.buckets
            ],
        }


def compute_opportunity_fit_score(
    *,
    website_url: str | None,
    website_status: str,
    checked_source_count: int,
    confirmed_audit_issues: list[str],
    audit_health_score: int | None,
    audit_source_url: str | None,
    has_https: bool | None,
    mobile_friendly: bool | None,
    incorporated_date: Any | None,
    verified_new_signal: bool,
    verified_hiring_or_expansion_signals: list[str],
    hiring_source_urls: list[str],
    industry: str | None,
    has_public_email: bool,
    has_public_phone: bool,
    contact_source_urls: list[str],
    last_evidence_at: datetime | None,
    all_source_urls: list[str],
    now: datetime | None = None,
) -> FitScoreBreakdown:
    """Calculate the transparent 7-factor Opportunity Fit Score (0-100)."""
    ref = now or datetime.now(timezone.utc)
    buckets: list[FitScoreBucket] = []

    # 1. No official website found (max 25)
    # Award full 25 ONLY when explicitly verified across checked sources (`none_found` with >=2 sources
    # or confirmed status); award partial 12 when single source (e.g., OSM only) lists no website!
    if website_url and website_url.strip():
        b1 = FitScoreBucket(
            key="no_website",
            label="No official website found",
            points=0,
            max_points=25,
            evidence=f"Official website listed: {website_url}",
            source_urls=[website_url],
        )
    elif website_status == "none_found" and checked_source_count >= 2:
        b1 = FitScoreBucket(
            key="no_website",
            label="No official website found",
            points=25,
            max_points=25,
            evidence=f"No official website found in {checked_source_count} checked sources.",
            source_urls=all_source_urls[:3],
        )
    elif not website_url and checked_source_count >= 1:
        b1 = FitScoreBucket(
            key="no_website",
            label="No official website found",
            points=12,
            max_points=25,
            evidence=(
                "No official website found in checked sources (only 1 source checked so far — "
                "verify before assuming no site exists)."
            ),
            source_urls=all_source_urls[:2],
        )
    else:
        b1 = FitScoreBucket(
            key="no_website",
            label="No official website found",
            points=0,
            max_points=25,
            evidence="Website status has not been checked yet.",
        )
    buckets.append(b1)

    # 2. Serious website problems (max 20)
    serious_pts = 0
    problem_notes: list[str] = []
    if has_https is False:
        serious_pts += 8
        problem_notes.append("missing HTTPS")
    if mobile_friendly is False:
        serious_pts += 6
        problem_notes.append("mobile usability issue")
    if audit_health_score is not None and audit_health_score < 55:
        serious_pts += 8
        problem_notes.append(f"low audit health ({audit_health_score}/100)")
    elif audit_health_score is not None and audit_health_score < 75:
        serious_pts += 4
        problem_notes.append(f"audit health needs improvement ({audit_health_score}/100)")
    if confirmed_audit_issues and serious_pts < 20:
        serious_pts += min(6, len(confirmed_audit_issues) * 2)
    serious_pts = min(20, serious_pts)
    if serious_pts > 0:
        summary = ", ".join(problem_notes) if problem_notes else f"{len(confirmed_audit_issues)} confirmed issue(s)"
        ev = f"Confirmed website issues: {summary}."
    else:
        ev = "No confirmed serious website problems on file."
    buckets.append(
        FitScoreBucket(
            key="website_problems",
            label="Serious website problems",
            points=serious_pts,
            max_points=20,
            evidence=ev,
            source_urls=[audit_source_url] if audit_source_url else [],
        )
    )

    # 3. Verified new business (max 15)
    new_pts = 0
    new_ev = "No verified incorporation/new-business date on file."
    if verified_new_signal:
        new_pts = 15
        new_ev = "Verified newly established business signal present."
    elif incorporated_date is not None:
        days_old = (ref.date() - incorporated_date).days
        if days_old <= 365:
            new_pts = 15
            new_ev = f"Verified incorporation date {incorporated_date} ({days_old} days ago)."
        elif days_old <= 730:
            new_pts = 8
            new_ev = f"Verified incorporation date {incorporated_date} (~{days_old // 30} months ago)."
        else:
            new_ev = f"Established business (incorporated {incorporated_date})."
    buckets.append(
        FitScoreBucket(
            key="new_business",
            label="Verified new business",
            points=new_pts,
            max_points=15,
            evidence=new_ev,
            source_urls=all_source_urls[:2] if new_pts > 0 else [],
        )
    )

    # 4. Public hiring or expansion evidence (max 15)
    hiring_pts = min(15, len(verified_hiring_or_expansion_signals) * 8)
    hiring_ev = (
        "; ".join(verified_hiring_or_expansion_signals[:2])
        if verified_hiring_or_expansion_signals
        else "No verified public hiring or expansion signals on file."
    )
    buckets.append(
        FitScoreBucket(
            key="hiring_expansion",
            label="Public hiring or expansion evidence",
            points=hiring_pts,
            max_points=15,
            evidence=hiring_ev,
            source_urls=hiring_source_urls[:3],
        )
    )

    # 5. Target industry relevance (max 10)
    ind_low = (industry or "").strip().lower()
    ind_match = any(k in ind_low for k in TARGET_INDUSTRIES) if ind_low else False
    buckets.append(
        FitScoreBucket(
            key="industry_relevance",
            label="Target industry relevance",
            points=10 if ind_match else 0,
            max_points=10,
            evidence=(
                f"Matches target Dubai B2B industry: {industry}."
                if ind_match
                else (f"Industry '{industry}' outside primary 6 target industries." if industry else "Industry not specified.")
            ),
        )
    )

    # 6. Public contact information (max 5)
    contact_pts = (3 if has_public_email else 0) + (2 if has_public_phone else 0)
    if contact_pts == 5:
        c_ev = "Both public business email and phone available."
    elif has_public_email:
        c_ev = "Public business email available (phone not found)."
    elif has_public_phone:
        c_ev = "Public business phone available (email not found)."
    else:
        c_ev = "No public business email or phone found yet."
    buckets.append(
        FitScoreBucket(
            key="public_contact",
            label="Public contact information",
            points=contact_pts,
            max_points=5,
            evidence=c_ev,
            source_urls=contact_source_urls[:3],
        )
    )

    # 7. Evidence freshness and reliability (max 10)
    fresh_pts = 0
    if checked_source_count >= 2:
        fresh_pts += 5
    elif checked_source_count == 1:
        fresh_pts += 2
    if last_evidence_at is not None:
        ev_dt = last_evidence_at if last_evidence_at.tzinfo else last_evidence_at.replace(tzinfo=timezone.utc)
        age_days = max(0, (ref - ev_dt).days)
        if age_days <= 14:
            fresh_pts += 5
        elif age_days <= 45:
            fresh_pts += 3
        elif age_days <= 90:
            fresh_pts += 1
    fresh_pts = min(10, fresh_pts)
    buckets.append(
        FitScoreBucket(
            key="evidence_freshness",
            label="Evidence freshness and reliability",
            points=fresh_pts,
            max_points=10,
            evidence=f"{checked_source_count} source record(s) on file"
            + (f"; latest check {last_evidence_at.date()}." if last_evidence_at else "."),
            source_urls=all_source_urls[:3],
        )
    )

    total = max(0, min(100, sum(b.points for b in buckets)))
    priority = "High Priority" if total >= 65 else ("Medium Priority" if total >= 40 else "Low Priority")
    return FitScoreBreakdown(
        total_score=total,
        priority_label=priority,
        disclaimer=FIT_SCORE_DISCLAIMER,
        buckets=buckets,
    )
