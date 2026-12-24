"""Repository storing public opportunities, avoiding duplicates, and syncing Radar safely."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    AuditLog,
    Company,
    CompanySource,
    OpportunityScore,
    OpportunitySignal,
    PublicOpportunity,
    ScanJob,
)
from app.db.repositories.company_repo import normalize_company_name
from app.db.repositories.radar_repo import RadarRepository
from app.services.opportunities.classifier import (
    OPPORTUNITY_LABELS,
    classify_public_item,
)
from app.services.opportunities.connectors import RawPublicOpportunity


class OpportunitiesRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def ingest_raw_items(
        self,
        raw_items: list[RawPublicOpportunity],
        *,
        location_keyword: str | None = None,
        reference_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Classify, deduplicate, persist companies/opportunities, and sync eligible Radar signals."""
        now = reference_time or datetime.now(timezone.utc)
        max_age = get_settings().opportunities_max_age_days

        created = 0
        duplicates_skipped = 0
        signals_synced = 0
        touched_company_ids: list[str] = []

        loc_filter = location_keyword.strip().lower() if location_keyword and location_keyword.strip() else None

        for raw in raw_items:
            if loc_filter:
                haystack = f"{raw.city} {raw.country} {raw.title} {raw.description}".lower()
                if loc_filter not in haystack:
                    continue

            classified = classify_public_item(
                title=raw.title,
                description=raw.description,
                tags=raw.tags,
                source_type=raw.source_type,
                published_at=raw.published_at,
                reference_time=now,
                max_age_days=max_age,
            )
            if classified is None:
                continue

            norm_name = normalize_company_name(raw.company_name)
            if not norm_name:
                continue

            # Find existing REAL company by normalized name + country + city (never touch MOCK records).
            company = self._session.scalar(
                select(Company).where(
                    Company.normalized_name == norm_name,
                    Company.country == raw.country,
                    Company.city == raw.city,
                    Company.is_mock.is_(False),
                )
            )
            if company is None:
                company = self._session.scalar(
                    select(Company).where(
                        Company.normalized_name == norm_name,
                        Company.is_mock.is_(False),
                    )
                )
            if company is None:
                company = Company(
                    legal_name=raw.company_name.strip()[:255],
                    normalized_name=norm_name,
                    country=raw.country.strip()[:100],
                    city=raw.city.strip()[:120],
                    website_status="unchecked",
                    crm_stage="new",
                    is_mock=False,
                    discovered_at=now,
                    last_seen_at=now,
                )
                self._session.add(company)
                self._session.flush()
            else:
                company.last_seen_at = now

            # Save CompanySource provenance (idempotent)
            existing_src = self._session.scalar(
                select(CompanySource).where(
                    CompanySource.company_id == company.id,
                    CompanySource.source_type == ("announcement" if raw.source_type == "rss_announcement" else "job_feed"),
                    CompanySource.source_url == raw.source_url,
                )
            )
            if existing_src is None:
                self._session.add(
                    CompanySource(
                        company_id=company.id,
                        source_type=("announcement" if raw.source_type == "rss_announcement" else "job_feed"),
                        source_name=raw.source_name,
                        source_url=raw.source_url,
                        attribution_text=f"Public source: {raw.source_name}",
                        raw_excerpt={"title": raw.title[:160]},
                        is_mock=False,
                        fetched_at=now,
                    )
                )

            # Avoid duplicate PublicOpportunity rows
            existing_opp = self._session.scalar(
                select(PublicOpportunity).where(
                    PublicOpportunity.company_id == company.id,
                    PublicOpportunity.opportunity_type == classified.opportunity_type,
                    PublicOpportunity.source_url == raw.source_url,
                )
            )
            if existing_opp is not None:
                duplicates_skipped += 1
                continue

            # Sync eligible digital-demand signal into Opportunity Radar (NEVER for ordinary non-digital news or expired posts!)
            radar_signal: OpportunitySignal | None = None
            if classified.contributes_to_score and classified.radar_category:
                sig_code = f"public_{classified.opportunity_type}"
                existing_sig = self._session.scalar(
                    select(OpportunitySignal).where(
                        OpportunitySignal.company_id == company.id,
                        OpportunitySignal.signal_code == sig_code,
                        OpportunitySignal.source_url == raw.source_url,
                    )
                )
                if existing_sig is None:
                    detected_at = raw.published_at or now
                    radar_signal = OpportunitySignal(
                        company_id=company.id,
                        category=classified.radar_category,
                        signal_code=sig_code,
                        title=f"{OPPORTUNITY_LABELS[classified.opportunity_type]}: {raw.title[:180]}",
                        evidence_summary=classified.evidence_excerpt,
                        source_url=raw.source_url,
                        base_points=classified.base_points,
                        confidence=classified.confidence_score,
                        is_active=True,
                        is_verified=(classified.verification_status == "confirmed_evidence"),
                        is_mock=False,
                        detected_at=detected_at,
                        expires_at=classified.expires_at,
                    )
                    self._session.add(radar_signal)
                    self._session.flush()
                    signals_synced += 1
                else:
                    radar_signal = existing_sig

            self._session.add(
                PublicOpportunity(
                    company_id=company.id,
                    company_name=company.legal_name,
                    radar_signal_id=radar_signal.id if radar_signal else None,
                    opportunity_type=classified.opportunity_type,
                    radar_category=classified.radar_category,
                    contributes_to_score=classified.contributes_to_score,
                    title=raw.title[:300],
                    short_description=classified.short_description,
                    classification_reason=classified.classification_reason,
                    evidence_excerpt=classified.evidence_excerpt,
                    source_name=raw.source_name[:150],
                    source_type=raw.source_type,
                    source_url=raw.source_url[:1000],
                    country=company.country,
                    city=company.city,
                    published_at=raw.published_at,
                    discovered_at=now,
                    expires_at=classified.expires_at,
                    confidence_level=classified.confidence_level,
                    confidence_score=classified.confidence_score,
                    verification_status=classified.verification_status,
                    is_mock=False,
                )
            )
            created += 1
            touched_company_ids.append(company.id)

        self._session.commit()

        # Recalculate Opportunity Radar scores cleanly for updated companies.
        radar_repo = RadarRepository(self._session)
        unique_ids = list(dict.fromkeys(touched_company_ids))
        for cid in unique_ids:
            radar_repo.recalculate_scores(
                company_id=cid,
                reference_time=now,
                actor="public_opp_radar_sync",
            )

        return {
            "opportunities_created": created,
            "duplicates_skipped": duplicates_skipped,
            "signals_synced": signals_synced,
            "scores_updated": len(unique_ids),
        }

    def record_scan_job(
        self,
        *,
        sources: list[str],
        total_fetched: int,
        total_created: int,
        total_duplicates: int,
        signals_synced: int,
        status: str,
        error_message: str | None = None,
    ) -> ScanJob:
        now = datetime.now(timezone.utc)
        job = ScanJob(
            scan_type="job_feed",
            query_params={"sources": sources},
            data_mode="live",
            status=status,
            items_fetched=total_fetched,
            companies_created=total_created,
            duplicates_merged=total_duplicates,
            signals_created=signals_synced,
            error_message=error_message,
            started_at=now,
            finished_at=now,
        )
        self._session.add(job)
        self._session.flush()
        self._session.add(
            AuditLog(
                actor="opportunities_scanner",
                action="opportunities.scan",
                entity_type="scan_job",
                entity_id=job.id,
                details_json={
                    "sources": sources,
                    "fetched": total_fetched,
                    "created": total_created,
                    "duplicates": total_duplicates,
                    "signals_synced": signals_synced,
                },
                is_mock=False,
            )
        )
        self._session.commit()
        self._session.refresh(job)
        return job

    def _enrich_row(
        self,
        opp: PublicOpportunity,
        company: Company,
        latest_score: OpportunityScore | None,
    ) -> dict[str, Any]:
        return {
            "id": opp.id,
            "company_id": company.id,
            "company_name": opp.company_name,
            "industry": company.industry,
            "country": opp.country or company.country,
            "city": opp.city or company.city,
            "opportunity_type": opp.opportunity_type,
            "opportunity_label": OPPORTUNITY_LABELS.get(opp.opportunity_type, opp.opportunity_type),
            "radar_category": opp.radar_category,
            "contributes_to_score": opp.contributes_to_score,
            "title": opp.title,
            "short_description": opp.short_description,
            "classification_reason": opp.classification_reason,
            "evidence_excerpt": opp.evidence_excerpt,
            "source_name": opp.source_name,
            "source_type": opp.source_type,
            "source_url": opp.source_url,
            "published_at": opp.published_at,
            "discovered_at": opp.discovered_at,
            "expires_at": opp.expires_at,
            "confidence_level": opp.confidence_level,
            "confidence_score": opp.confidence_score,
            "verification_status": opp.verification_status,
            "is_mock": opp.is_mock or company.is_mock,
            "radar_score": latest_score.total_score if latest_score else None,
            "radar_tier": latest_score.priority_tier if latest_score else None,
        }

    def list_opportunities(
        self,
        *,
        search: str | None = None,
        country: str | None = None,
        city: str | None = None,
        industry: str | None = None,
        opportunity_type: str | None = None,
        confidence_level: str | None = None,
        priority: str | None = None,
        discovered_after: datetime | None = None,
        data_type: str = "real",
        sort_by: str = "newest_discovered",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        rows = list(
            self._session.execute(
                select(PublicOpportunity, Company).join(
                    Company, PublicOpportunity.company_id == Company.id
                )
            ).all()
        )

        # Latest scores map
        score_rows = list(
            self._session.scalars(
                select(OpportunityScore).order_by(OpportunityScore.calculated_at.desc())
            ).all()
        )
        score_map: dict[str, OpportunityScore] = {}
        for s in score_rows:
            score_map.setdefault(s.company_id, s)

        all_items = [
            self._enrich_row(opp, comp, score_map.get(comp.id))
            for opp, comp in rows
        ]

        if data_type == "real":
            scoped = [i for i in all_items if not i["is_mock"]]
        elif data_type == "mock":
            scoped = [i for i in all_items if i["is_mock"]]
        else:
            scoped = all_items

        summary = {
            "total": len(scoped),
            "developer_hiring": sum(1 for i in scoped if i["opportunity_type"] == "developer_hiring"),
            "website_projects": sum(
                1
                for i in scoped
                if i["opportunity_type"]
                in {"website_development", "website_redesign", "ecommerce_development"}
            ),
            "software_development": sum(
                1
                for i in scoped
                if i["opportunity_type"] in {"software_development", "technology_modernization"}
            ),
            "business_expansion": sum(
                1 for i in scoped if i["opportunity_type"] == "business_expansion"
            ),
        }

        filter_options = {
            "countries": sorted({i["country"] for i in scoped if i["country"]}),
            "cities": sorted({i["city"] for i in scoped if i["city"]}),
            "industries": sorted({i["industry"] for i in scoped if i["industry"]}),
        }

        filtered = scoped
        if search and search.strip():
            q = search.strip().lower()
            filtered = [
                i
                for i in filtered
                if q in i["company_name"].lower()
                or q in i["title"].lower()
                or q in (i["evidence_excerpt"] or "").lower()
                or q in i["source_name"].lower()
            ]
        if country:
            filtered = [i for i in filtered if i["country"].lower() == country.lower()]
        if city:
            filtered = [i for i in filtered if i["city"].lower() == city.lower()]
        if industry:
            filtered = [i for i in filtered if (i["industry"] or "").lower() == industry.lower()]
        if opportunity_type:
            filtered = [i for i in filtered if i["opportunity_type"] == opportunity_type]
        if confidence_level:
            filtered = [i for i in filtered if i["confidence_level"] == confidence_level]
        if priority:
            filtered = [i for i in filtered if i["radar_tier"] == priority]
        if discovered_after is not None:
            cutoff = discovered_after.replace(tzinfo=timezone.utc) if discovered_after.tzinfo is None else discovered_after.astimezone(timezone.utc)
            filtered = [
                i
                for i in filtered
                if (
                    i["discovered_at"].replace(tzinfo=timezone.utc)
                    if i["discovered_at"].tzinfo is None
                    else i["discovered_at"]
                )
                >= cutoff
            ]

        if sort_by == "highest_score":
            filtered.sort(key=lambda i: (i["radar_score"] or 0, i["confidence_score"]), reverse=True)
        elif sort_by == "highest_confidence":
            filtered.sort(key=lambda i: (i["confidence_score"], i["radar_score"] or 0), reverse=True)
        elif sort_by == "newest_published":
            filtered.sort(
                key=lambda i: (
                    i["published_at"].isoformat() if i["published_at"] else "",
                    i["discovered_at"].isoformat(),
                ),
                reverse=True,
            )
        else:
            filtered.sort(key=lambda i: i["discovered_at"].isoformat(), reverse=True)

        total_filtered = len(filtered)
        return {
            "items": filtered[offset : offset + limit],
            "total": total_filtered,
            "limit": limit,
            "offset": offset,
            "summary": summary,
            "filter_options": filter_options,
        }

    def get_detail(self, opportunity_id: str) -> dict[str, Any] | None:
        opp = self._session.get(PublicOpportunity, opportunity_id)
        if opp is None:
            return None
        company = self._session.get(Company, opp.company_id)
        if company is None:
            return None
        latest_score = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )
        base = self._enrich_row(opp, company, latest_score)

        signal_points = 0.0
        signal_expired = opp.verification_status == "expired"
        if latest_score and opp.radar_signal_id:
            sig_obj = self._session.get(OpportunitySignal, opp.radar_signal_id)
            if sig_obj:
                for ev in (latest_score.category_breakdown or {}).get("signals", []):
                    if ev.get("signal_code") == sig_obj.signal_code and ev.get("source_url") == sig_obj.source_url:
                        signal_points = float(ev.get("effective_points", 0.0))
                        signal_expired = bool(ev.get("expired", False))
                        break

        return {
            **base,
            "company_website_url": company.website_url,
            "company_website_status": company.website_status,
            "company_crm_stage": company.crm_stage,
            "radar_summary": latest_score.summary_text if latest_score else None,
            "radar_signal_points": signal_points,
            "radar_signal_expired": signal_expired,
        }
