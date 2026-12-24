"""Repository connecting Opportunity Radar pure-Python engines to SQLAlchemy."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AuditLog,
    Company,
    CompanySource,
    OpportunityScore,
    OpportunitySignal,
    WebsiteAudit,
)
from app.services.dedup import CompanyFingerprint, DuplicateMatch, find_duplicate_pairs
from app.services.radar.scoring import (
    CATEGORY_CAPS,
    SCORING_VERSION,
    SignalInput,
    calculate_opportunity_score,
)


def _company_to_fingerprint(company: Company) -> CompanyFingerprint:
    return CompanyFingerprint(
        id=company.id,
        legal_name=company.legal_name,
        country=company.country,
        city=company.city,
        website_url=company.website_url,
        website_domain=company.website_domain,
        public_phone=company.public_phone,
        osm_id=company.osm_id,
        registry_number=company.registry_number,
        latitude=company.latitude,
        longitude=company.longitude,
        is_mock=company.is_mock,
    )


class RadarRepository:
    """Handles Radar persistence, score recalculation, filtering, and duplicate lookup."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def recalculate_scores(
        self,
        *,
        company_id: str | None = None,
        reference_time: datetime | None = None,
        actor: str = "local_user",
    ) -> dict[str, Any]:
        """Recompute deterministic scores and upsert rows without creating duplicates."""
        ref = reference_time or datetime.now(timezone.utc)
        stmt = select(Company)
        if company_id is not None:
            stmt = stmt.where(Company.id == company_id)

        companies = list(self._session.scalars(stmt).all())
        scores_created = 0
        scores_updated = 0

        for company in companies:
            db_signals = list(
                self._session.scalars(
                    select(OpportunitySignal).where(OpportunitySignal.company_id == company.id)
                ).all()
            )
            signal_inputs = [
                SignalInput(
                    signal_code=sig.signal_code,
                    category=sig.category,
                    title=sig.title,
                    evidence_summary=sig.evidence_summary,
                    source_url=sig.source_url,
                    base_points=sig.base_points,
                    confidence=sig.confidence,
                    detected_at=sig.detected_at,
                    expires_at=sig.expires_at,
                    is_active=sig.is_active,
                    is_verified=sig.is_verified,
                    is_mock=sig.is_mock,
                )
                for sig in db_signals
            ]
            result = calculate_opportunity_score(
                company.legal_name,
                signal_inputs,
                reference_time=ref,
            )

            existing_scores = list(
                self._session.scalars(
                    select(OpportunityScore)
                    .where(
                        OpportunityScore.company_id == company.id,
                        OpportunityScore.scoring_version == result.scoring_version,
                    )
                    .order_by(OpportunityScore.calculated_at.desc())
                ).all()
            )

            if existing_scores:
                target = existing_scores[0]
                target.total_score = result.total_score
                target.priority_tier = result.priority_tier
                target.category_breakdown = result.category_breakdown
                target.analysis_engine = result.analysis_engine
                target.summary_text = result.summary_text
                target.recommended_service = result.recommended_service
                target.is_mock = company.is_mock
                target.calculated_at = ref
                # Clean any legacy duplicate rows for the same company + scoring version.
                for extra in existing_scores[1:]:
                    self._session.delete(extra)
                scores_updated += 1
            else:
                self._session.add(
                    OpportunityScore(
                        company_id=company.id,
                        total_score=result.total_score,
                        priority_tier=result.priority_tier,
                        category_breakdown=result.category_breakdown,
                        analysis_engine=result.analysis_engine,
                        summary_text=result.summary_text,
                        recommended_service=result.recommended_service,
                        scoring_version=result.scoring_version,
                        is_mock=company.is_mock,
                        calculated_at=ref,
                    )
                )
                scores_created += 1

        self._session.add(
            AuditLog(
                actor=actor,
                action="radar.recalculate",
                entity_type="opportunity_score",
                entity_id=company_id,
                details_json={
                    "companies_scored": len(companies),
                    "scores_created": scores_created,
                    "scores_updated": scores_updated,
                    "scoring_version": SCORING_VERSION,
                },
                is_mock=bool(companies) and all(c.is_mock for c in companies),
            )
        )
        self._session.commit()

        return {
            "companies_scored": len(companies),
            "scores_created": scores_created,
            "scores_updated": scores_updated,
            "scoring_version": SCORING_VERSION,
        }

    def find_duplicates(self) -> list[DuplicateMatch]:
        """Run conservative duplicate detection across all stored companies."""
        companies = list(self._session.scalars(select(Company)).all())
        fingerprints = [_company_to_fingerprint(c) for c in companies]
        return find_duplicate_pairs(fingerprints)

    def _latest_scores_by_company(self) -> dict[str, OpportunityScore]:
        rows = list(
            self._session.scalars(
                select(OpportunityScore).order_by(OpportunityScore.calculated_at.desc())
            ).all()
        )
        latest: dict[str, OpportunityScore] = {}
        for row in rows:
            latest.setdefault(row.company_id, row)
        return latest

    def list_opportunities(
        self,
        *,
        search: str | None = None,
        industry: str | None = None,
        location: str | None = None,
        priority: str | None = None,
        min_score: int = 0,
        max_score: int = 100,
        is_mock: bool | None = None,
        sort_by: str = "score_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return filtered, sorted Radar feed items, KPI summary, and filter options."""
        companies = list(self._session.scalars(select(Company)).all())
        latest_scores = self._latest_scores_by_company()
        duplicate_pairs = find_duplicate_pairs([_company_to_fingerprint(c) for c in companies])
        duplicate_company_ids = {
            cid
            for pair in duplicate_pairs
            for cid in (pair.company_a_id, pair.company_b_id)
        }

        industries = sorted({c.industry for c in companies if c.industry})
        locations = sorted(
            {
                f"{c.city}, {c.country}".strip(", ")
                for c in companies
                if c.city or c.country
            }
        )

        # Build full enriched list (small local SQLite dataset keeps stats & sorting exact).
        all_items: list[dict[str, Any]] = []
        for company in companies:
            score_row = latest_scores.get(company.id)
            if score_row is None:
                continue

            breakdown = score_row.category_breakdown or {}
            raw_signals = breakdown.get("signals", [])
            active_signals = [s for s in raw_signals if not s.get("expired")]
            newest_signal_at = max(
                (s.get("detected_at") for s in raw_signals if s.get("detected_at")),
                default=None,
            )

            top_signals = [
                {
                    "category": s["category"],
                    "title": s["title"],
                    "effective_points": s["effective_points"],
                    "expired": bool(s.get("expired")),
                    "detected_at": s["detected_at"],
                }
                for s in raw_signals[:4]
            ]

            all_items.append(
                {
                    "company_id": company.id,
                    "legal_name": company.legal_name,
                    "industry": company.industry,
                    "country": company.country,
                    "city": company.city,
                    "website_url": company.website_url,
                    "website_status": company.website_status,
                    "total_score": score_row.total_score,
                    "priority_tier": score_row.priority_tier,
                    "recommended_service": score_row.recommended_service,
                    "summary_text": score_row.summary_text,
                    "top_signals": top_signals,
                    "active_signal_count": len(active_signals),
                    "newest_signal_at": newest_signal_at,
                    "calculated_at": score_row.calculated_at,
                    "is_mock": company.is_mock or score_row.is_mock,
                    "has_duplicate_warning": company.id in duplicate_company_ids,
                }
            )

        # Compute overall summary stats before user filters narrow the table.
        total_all = len(all_items)
        summary = {
            "total_opportunities": total_all,
            "hot_count": sum(1 for item in all_items if item["priority_tier"] == "hot"),
            "warm_count": sum(1 for item in all_items if item["priority_tier"] == "warm"),
            "watch_count": sum(1 for item in all_items if item["priority_tier"] == "watch"),
            "avg_score": round(
                sum(item["total_score"] for item in all_items) / total_all, 1
            )
            if total_all
            else 0.0,
            "mock_count": sum(1 for item in all_items if item["is_mock"]),
            "duplicate_alerts_count": len(duplicate_pairs),
        }

        filtered = all_items
        if search and search.strip():
            q = search.strip().lower()
            filtered = [
                item
                for item in filtered
                if q in item["legal_name"].lower()
                or q in (item["industry"] or "").lower()
                or q in item["city"].lower()
                or q in item["country"].lower()
                or any(q in sig["title"].lower() for sig in item["top_signals"])
            ]
        if industry and industry.strip():
            ind = industry.strip().lower()
            filtered = [item for item in filtered if (item["industry"] or "").lower() == ind]
        if location and location.strip():
            loc = location.strip().lower()
            filtered = [
                item
                for item in filtered
                if loc in f"{item['city']}, {item['country']}".lower()
                or loc == item["city"].lower()
                or loc == item["country"].lower()
            ]
        if priority:
            filtered = [item for item in filtered if item["priority_tier"] == priority]
        if is_mock is not None:
            filtered = [item for item in filtered if item["is_mock"] is is_mock]

        filtered = [
            item for item in filtered if min_score <= item["total_score"] <= max_score
        ]

        if sort_by == "newest_signal":
            filtered.sort(
                key=lambda item: (
                    item["newest_signal_at"] or "",
                    item["total_score"],
                    item["legal_name"].lower(),
                ),
                reverse=True,
            )
        else:
            filtered.sort(
                key=lambda item: (
                    item["total_score"],
                    item["newest_signal_at"] or "",
                    item["legal_name"].lower(),
                ),
                reverse=True,
            )

        total_filtered = len(filtered)
        page_items = filtered[offset : offset + limit]

        return {
            "items": page_items,
            "total": total_filtered,
            "limit": limit,
            "offset": offset,
            "summary": summary,
            "filter_options": {
                "industries": industries,
                "locations": locations,
            },
            "scoring_weights": dict(CATEGORY_CAPS),
            "contains_mock_data": any(item["is_mock"] for item in all_items),
        }

    def get_opportunity_detail(self, company_id: str) -> dict[str, Any] | None:
        """Fetch full Radar breakdown, sources, latest audit, and duplicate alerts."""
        company = self._session.get(Company, company_id)
        if company is None:
            return None

        score_row = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )
        if score_row is None:
            self.recalculate_scores(company_id=company.id, actor="system")
            score_row = self._session.scalar(
                select(OpportunityScore)
                .where(OpportunityScore.company_id == company.id)
                .order_by(OpportunityScore.calculated_at.desc())
            )

        assert score_row is not None
        breakdown = score_row.category_breakdown or {}

        sources = list(
            self._session.scalars(
                select(CompanySource)
                .where(CompanySource.company_id == company.id)
                .order_by(CompanySource.fetched_at.desc())
            ).all()
        )
        latest_audit = self._session.scalar(
            select(WebsiteAudit)
            .where(WebsiteAudit.company_id == company.id)
            .order_by(WebsiteAudit.audited_at.desc())
        )
        all_dups = self.find_duplicates()
        related_dups = [
            {
                "company_a_id": pair.company_a_id,
                "company_a_name": pair.company_a_name,
                "company_b_id": pair.company_b_id,
                "company_b_name": pair.company_b_name,
                "confidence": pair.confidence,
                "match_type": pair.match_type,
                "recommended_action": pair.recommended_action,
                "reasons": pair.reasons,
                "is_mock_pair": pair.is_mock_pair,
            }
            for pair in all_dups
            if company.id in (pair.company_a_id, pair.company_b_id)
        ]

        return {
            "company_id": company.id,
            "legal_name": company.legal_name,
            "industry": company.industry,
            "country": company.country,
            "city": company.city,
            "full_address": company.full_address,
            "website_url": company.website_url,
            "website_domain": company.website_domain,
            "website_status": company.website_status,
            "incorporated_date": (
                company.incorporated_date.isoformat() if company.incorporated_date else None
            ),
            "public_contact_email": company.public_contact_email,
            "public_phone": company.public_phone,
            "crm_stage": company.crm_stage,
            "notes": company.notes,
            "is_mock": company.is_mock or score_row.is_mock,
            "total_score": score_row.total_score,
            "raw_capped_sum": float(breakdown.get("raw_capped_sum", score_row.total_score)),
            "priority_tier": score_row.priority_tier,
            "analysis_engine": score_row.analysis_engine,
            "scoring_version": score_row.scoring_version,
            "summary_text": score_row.summary_text,
            "recommended_service": score_row.recommended_service,
            "calculated_at": score_row.calculated_at,
            "formula": breakdown.get("formula", ""),
            "categories": breakdown.get("categories", {}),
            "signals": breakdown.get("signals", []),
            "sources": [
                {
                    "id": s.id,
                    "source_type": s.source_type,
                    "source_name": s.source_name,
                    "source_url": s.source_url,
                    "attribution_text": s.attribution_text,
                    "is_mock": s.is_mock,
                    "fetched_at": s.fetched_at,
                }
                for s in sources
            ],
            "latest_audit": (
                {
                    "audited_url": latest_audit.audited_url,
                    "audit_engine": latest_audit.audit_engine,
                    "is_reachable": latest_audit.is_reachable,
                    "http_status": latest_audit.http_status,
                    "has_https": latest_audit.has_https,
                    "ssl_valid": latest_audit.ssl_valid,
                    "mobile_friendly": latest_audit.mobile_friendly,
                    "performance_score": latest_audit.performance_score,
                    "seo_score": latest_audit.seo_score,
                    "accessibility_score": latest_audit.accessibility_score,
                    "best_practices_score": latest_audit.best_practices_score,
                    "broken_links_count": latest_audit.broken_links_count,
                    "detected_tech": latest_audit.detected_tech,
                    "issues_json": latest_audit.issues_json,
                    "is_mock": latest_audit.is_mock,
                    "audited_at": latest_audit.audited_at,
                }
                if latest_audit
                else None
            ),
            "duplicate_warnings": related_dups,
        }
