"""Repository persisting real OpenStreetMap discoveries cleanly without overwriting manual edits."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    AuditLog,
    BusinessContact,
    Company,
    CompanySource,
    HttpCache,
    OpportunityScore,
    OpportunitySignal,
    PublicOpportunity,
    ScanJob,
    WebsiteAudit,
)
from app.db.repositories.company_repo import extract_domain, normalize_company_name
from app.db.repositories.radar_repo import RadarRepository
from app.services.connectors.osm_overpass import (
    OSM_ATTRIBUTION,
    DiscoveredBusiness,
)
from app.services.connectors.tavily_search import TavilyBusinessResult
from app.services.radar.fit_score import compute_opportunity_fit_score

WEBSITE_NOT_FOUND_LABEL = "No official website found in checked sources."


def website_display_label(website_url: str | None, website_status: str) -> str:
    if website_url and website_status == "active":
        return "Website available"
    if website_status == "broken":
        return "Website reachable issue"
    if website_status == "none_found" or not website_url:
        return WEBSITE_NOT_FOUND_LABEL
    return "Unchecked"


class DiscoveryRepository:
    """Stores, deduplicates, filters, and links OSM-discovered businesses to CRM & Radar."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def persist_osm_results(
        self,
        businesses: list[DiscoveredBusiness],
        *,
        query_params: dict[str, Any],
        from_cache: bool,
        actor: str = "osm_discovery",
        reference_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Upsert discovered REAL businesses safely, preserving manual edits and MOCK separation."""
        now = reference_time or datetime.now(timezone.utc)

        scan_job = ScanJob(
            scan_type="osm",
            query_params={**query_params, "from_cache": from_cache},
            data_mode="live",
            status="running",
            items_fetched=len(businesses),
            started_at=now,
        )
        self._session.add(scan_job)
        self._session.flush()

        companies_created = 0
        companies_updated = 0
        duplicates_skipped = 0
        signals_created = 0
        touched_company_ids: list[str] = []

        for item in businesses:
            norm_name = normalize_company_name(item.legal_name)
            # 1. Primary lookup by unique OSM element ID (never matches MOCK records).
            existing = self._session.scalar(
                select(Company).where(Company.osm_id == item.osm_id)
            )
            # 2. Secondary lookup by normalized name + country + city among REAL records.
            if existing is None:
                existing = self._session.scalar(
                    select(Company).where(
                        Company.normalized_name == norm_name,
                        Company.country == item.country,
                        Company.city == item.city,
                        Company.is_mock.is_(False),
                    )
                )

            if existing is None:
                company = Company(
                    legal_name=item.legal_name,
                    normalized_name=norm_name,
                    industry=item.industry,
                    country=item.country,
                    city=item.city,
                    full_address=item.full_address,
                    latitude=item.latitude,
                    longitude=item.longitude,
                    osm_id=item.osm_id,
                    website_url=item.website_url,
                    website_domain=extract_domain(item.website_url),
                    website_status=item.website_status,
                    public_phone=item.public_phone,
                    public_contact_email=item.public_contact_email,
                    crm_stage="new",
                    saved_to_crm=False,
                    is_mock=False,
                    data_status="REAL",
                    business_description=item.business_description,
                    manually_edited_fields=[],
                    discovered_at=now,
                    last_seen_at=now,
                )
                self._session.add(company)
                self._session.flush()
                companies_created += 1
            else:
                # Never overwrite a MOCK record with live OSM data.
                if existing.is_mock:
                    duplicates_skipped += 1
                    continue

                manual_fields = set(existing.manually_edited_fields or [])
                updated_any = False

                candidate_fields: dict[str, Any] = {
                    "osm_id": item.osm_id,
                    "industry": item.industry,
                    "full_address": item.full_address,
                    "latitude": item.latitude,
                    "longitude": item.longitude,
                    "website_url": item.website_url,
                    "website_status": item.website_status,
                    "public_phone": item.public_phone,
                    "public_contact_email": item.public_contact_email,
                    "business_description": item.business_description,
                }
                for field_name, new_value in candidate_fields.items():
                    if field_name in manual_fields or new_value is None:
                        continue
                    current_value = getattr(existing, field_name)
                    # Only fill missing fields or update osm_id; never erase existing richer data.
                    if current_value is None or (field_name == "osm_id" and current_value != new_value):
                        setattr(existing, field_name, new_value)
                        if field_name == "website_url":
                            existing.website_domain = extract_domain(new_value)
                        updated_any = True

                existing.last_seen_at = now
                if existing.discovered_at is None:
                    existing.discovered_at = now

                if updated_any:
                    companies_updated += 1
                else:
                    duplicates_skipped += 1
                company = existing

            touched_company_ids.append(company.id)

            # Save official OpenStreetMap source URL & ODbL attribution (idempotent).
            existing_source = self._session.scalar(
                select(CompanySource).where(
                    CompanySource.company_id == company.id,
                    CompanySource.source_type == "osm",
                    CompanySource.source_url == item.osm_url,
                )
            )
            if existing_source is None:
                self._session.add(
                    CompanySource(
                        company_id=company.id,
                        scan_job_id=scan_job.id,
                        source_type="osm",
                        source_name="OpenStreetMap / Overpass API",
                        source_url=item.osm_url,
                        attribution_text=OSM_ATTRIBUTION,
                        raw_excerpt=item.raw_tags,
                        is_mock=False,
                        fetched_at=now,
                    )
                )
            else:
                existing_source.fetched_at = now
                existing_source.raw_excerpt = item.raw_tags

            # Opportunity Radar integration: NEVER award points purely from missing OSM tags.
            if not item.website_url and "website_url" not in set(company.manually_edited_fields or []):
                sig_code = "osm_website_not_listed"
                existing_sig = self._session.scalar(
                    select(OpportunitySignal).where(
                        OpportunitySignal.company_id == company.id,
                        OpportunitySignal.signal_code == sig_code,
                        OpportunitySignal.source_url == item.osm_url,
                    )
                )
                if existing_sig is None:
                    self._session.add(
                        OpportunitySignal(
                            company_id=company.id,
                            category="no_website",
                            signal_code=sig_code,
                            title="Website not found in OpenStreetMap listing (unverified)",
                            evidence_summary=(
                                "OpenStreetMap does not list a website URL for this business. "
                                "This does NOT confirm the company lacks a website — excluded from score (0 pts) until verified."
                            ),
                            source_url=item.osm_url,
                            base_points=25.0,
                            confidence=0.35,
                            is_active=True,
                            is_verified=False,
                            is_mock=False,
                            detected_at=now,
                        )
                    )
                    signals_created += 1

        scan_job.status = "completed"
        scan_job.companies_created = companies_created
        scan_job.duplicates_merged = duplicates_skipped
        scan_job.signals_created = signals_created
        scan_job.finished_at = datetime.now(timezone.utc)

        self._session.add(
            AuditLog(
                actor=actor,
                action="discovery.osm_scan",
                entity_type="scan_job",
                entity_id=scan_job.id,
                details_json={
                    "from_cache": from_cache,
                    "items_fetched": len(businesses),
                    "companies_created": companies_created,
                    "companies_updated": companies_updated,
                    "duplicates_skipped": duplicates_skipped,
                    "signals_created": signals_created,
                },
                is_mock=False,
            )
        )
        self._session.commit()

        # Recalculate Opportunity Radar scores cleanly for each newly touched company.
        radar_repo = RadarRepository(self._session)
        unique_ids = list(dict.fromkeys(touched_company_ids))
        for cid in unique_ids:
            radar_repo.recalculate_scores(
                company_id=cid,
                reference_time=now,
                actor="osm_radar_sync",
            )

        return {
            "scan_job_id": scan_job.id,
            "from_cache": from_cache,
            "items_fetched": len(businesses),
            "companies_created": companies_created,
            "companies_updated": companies_updated,
            "duplicates_skipped": duplicates_skipped,
            "signals_created": signals_created,
            "scores_calculated": len(unique_ids),
            "discovered_at": now,
        }

    def _enrich_item(self, company: Company) -> dict[str, Any]:
        osm_source = self._session.scalar(
            select(CompanySource)
            .where(
                CompanySource.company_id == company.id,
                CompanySource.source_type == "osm",
            )
            .order_by(CompanySource.fetched_at.desc())
        )
        latest_score = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )
        unverified_count = int(
            self._session.scalar(
                select(func.count())
                .select_from(OpportunitySignal)
                .where(
                    OpportunitySignal.company_id == company.id,
                    OpportunitySignal.is_verified.is_(False),
                    OpportunitySignal.is_mock.is_(False),
                    OpportunitySignal.is_active.is_(True),
                )
            )
            or 0
        )

        osm_url = (
            osm_source.source_url
            if osm_source is not None
            else (f"https://www.openstreetmap.org/{company.osm_id}" if company.osm_id else None)
        )

        return {
            "id": company.id,
            "legal_name": company.legal_name,
            "industry": company.industry,
            "city": company.city,
            "country": company.country,
            "full_address": company.full_address,
            "latitude": company.latitude,
            "longitude": company.longitude,
            "website_url": company.website_url,
            "website_status": company.website_status,
            "website_status_label": website_display_label(
                company.website_url, company.website_status
            ),
            "public_phone": company.public_phone,
            "public_contact_email": company.public_contact_email,
            "osm_id": company.osm_id,
            "osm_source_url": osm_url,
            "attribution_text": (
                osm_source.attribution_text
                if osm_source is not None
                else (OSM_ATTRIBUTION if company.osm_id else None)
            ),
            "crm_stage": company.crm_stage,
            "saved_to_crm": company.saved_to_crm,
            "is_mock": company.is_mock,
            "data_status": "MOCK" if company.is_mock else (company.data_status or "REAL"),
            "business_description": company.business_description,
            "radar_score": latest_score.total_score if latest_score else None,
            "radar_tier": latest_score.priority_tier if latest_score else None,
            "has_unverified_signals": unverified_count > 0,
            "discovered_at": company.discovered_at,
            "last_seen_at": company.last_seen_at,
            "created_at": company.created_at,
        }

    def list_businesses(
        self,
        *,
        search: str | None = None,
        industry: str | None = None,
        city: str | None = None,
        country: str | None = None,
        website_filter: str = "all",
        contact_filter: str = "all",
        data_filter: str = "real",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        filters = []
        if data_filter == "real":
            filters.append(Company.is_mock.is_(False))
        elif data_filter == "mock":
            filters.append(Company.is_mock.is_(True))

        if search and search.strip():
            pattern = f"%{search.strip().lower()}%"
            filters.append(
                or_(
                    func.lower(Company.legal_name).like(pattern),
                    func.lower(func.coalesce(Company.industry, "")).like(pattern),
                    func.lower(func.coalesce(Company.full_address, "")).like(pattern),
                    func.lower(Company.city).like(pattern),
                )
            )
        if industry and industry.strip():
            filters.append(func.lower(func.coalesce(Company.industry, "")) == industry.strip().lower())
        if city and city.strip():
            filters.append(func.lower(Company.city) == city.strip().lower())
        if country and country.strip():
            filters.append(func.lower(Company.country) == country.strip().lower())

        if website_filter == "available":
            filters.append(Company.website_url.is_not(None))
        elif website_filter == "not_found":
            filters.append(Company.website_url.is_(None))

        if contact_filter == "any":
            filters.append(
                or_(
                    Company.public_phone.is_not(None),
                    Company.public_contact_email.is_not(None),
                )
            )
        elif contact_filter == "email":
            filters.append(Company.public_contact_email.is_not(None))
        elif contact_filter == "phone":
            filters.append(Company.public_phone.is_not(None))

        total = int(self._session.scalar(select(func.count()).select_from(Company).where(*filters)) or 0)
        rows = list(
            self._session.scalars(
                select(Company)
                .where(*filters)
                .order_by(Company.discovered_at.desc(), Company.created_at.desc())
                .limit(limit)
                .offset(offset)
            ).all()
        )

        # Build filter dropdown options scoped to the selected data_filter (REAL vs MOCK separation).
        opt_filters = []
        if data_filter == "real":
            opt_filters.append(Company.is_mock.is_(False))
        elif data_filter == "mock":
            opt_filters.append(Company.is_mock.is_(True))
        all_for_opts = list(self._session.scalars(select(Company).where(*opt_filters)).all())

        return {
            "items": [self._enrich_item(c) for c in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
            "filter_options": {
                "industries": sorted({c.industry for c in all_for_opts if c.industry}),
                "cities": sorted({c.city for c in all_for_opts if c.city}),
                "countries": sorted({c.country for c in all_for_opts if c.country}),
            },
        }

    def get_business_detail(self, company_id: str) -> dict[str, Any] | None:
        company = self._session.get(Company, company_id)
        if company is None:
            return None

        base = self._enrich_item(company)
        sources = list(
            self._session.scalars(
                select(CompanySource)
                .where(CompanySource.company_id == company.id)
                .order_by(CompanySource.fetched_at.desc())
            ).all()
        )
        latest_score = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )
        signals = (latest_score.category_breakdown or {}).get("signals", []) if latest_score else []

        return {
            **base,
            "website_domain": company.website_domain,
            "notes": company.notes,
            "manually_edited_fields": list(company.manually_edited_fields or []),
            "sources": [
                {
                    "id": s.id,
                    "source_type": s.source_type,
                    "source_name": s.source_name,
                    "source_url": s.source_url,
                    "attribution_text": s.attribution_text,
                    "is_mock": s.is_mock,
                    "fetched_at": s.fetched_at.isoformat(),
                }
                for s in sources
            ],
            "radar_summary": latest_score.summary_text if latest_score else None,
            "radar_signals": signals,
            "fit_score": self.compute_company_fit_score(company.id),
        }

    def persist_tavily_results(
        self,
        results: list[TavilyBusinessResult],
        *,
        query_params: dict[str, Any],
        from_cache: bool,
    ) -> dict[str, Any]:
        """Persist optional Tavily real-web discovery hits (never overwrites manual edits or MOCK)."""
        now = datetime.now(timezone.utc)
        created = 0
        updated = 0
        duplicates = 0
        touched_ids: list[str] = []

        for item in results:
            norm_name = normalize_company_name(item.company_name)
            if not norm_name:
                continue
            existing = self._session.scalar(
                select(Company).where(
                    Company.normalized_name == norm_name,
                    Company.country == item.country,
                    Company.city == item.city,
                    Company.is_mock.is_(False),
                )
            )
            if existing is None:
                company = Company(
                    legal_name=item.company_name,
                    normalized_name=norm_name,
                    industry=item.industry,
                    country=item.country,
                    city=item.city,
                    website_url=item.website_url,
                    website_domain=extract_domain(item.website_url),
                    website_status="active" if item.website_url else "unchecked",
                    business_description=item.business_description,
                    crm_stage="new",
                    saved_to_crm=False,
                    is_mock=False,
                    data_status="REAL",
                    discovered_at=now,
                    last_seen_at=now,
                )
                self._session.add(company)
                self._session.flush()
                created += 1
            else:
                manual = set(existing.manually_edited_fields or [])
                changed = False
                if not existing.website_url and item.website_url and "website_url" not in manual:
                    existing.website_url = item.website_url
                    existing.website_domain = extract_domain(item.website_url)
                    existing.website_status = "active"
                    changed = True
                if not existing.business_description and item.business_description:
                    existing.business_description = item.business_description
                    changed = True
                existing.last_seen_at = now
                if changed:
                    updated += 1
                else:
                    duplicates += 1
                company = existing

            touched_ids.append(company.id)
            existing_src = self._session.scalar(
                select(CompanySource).where(
                    CompanySource.company_id == company.id,
                    CompanySource.source_type == "search",
                    CompanySource.source_url == item.source_url,
                )
            )
            if existing_src is None:
                self._session.add(
                    CompanySource(
                        company_id=company.id,
                        source_type="search",
                        source_name="Tavily Search API",
                        source_url=item.source_url,
                        attribution_text="Discovered via Tavily Web Search",
                        raw_excerpt={"title": item.snippet_source_title},
                        is_mock=False,
                        fetched_at=now,
                    )
                )

        self._session.add(
            AuditLog(
                actor="tavily_search",
                action="discovery.tavily_search",
                entity_type="scan_job",
                is_mock=False,
                details_json={
                    "query_params": query_params,
                    "from_cache": from_cache,
                    "items_fetched": len(results),
                    "companies_created": created,
                    "companies_updated": updated,
                    "duplicates_skipped": duplicates,
                },
            )
        )
        self._session.commit()
        return {
            "items_fetched": len(results),
            "companies_created": created,
            "companies_updated": updated,
            "duplicates_skipped": duplicates,
            "touched_ids": touched_ids,
        }

    def compute_company_fit_score(self, company_id: str) -> dict[str, Any] | None:
        """Compute the explainable 7-factor Opportunity Fit Score (0-100) from DB evidence."""
        company = self._session.get(Company, company_id)
        if company is None:
            return None

        sources = list(
            self._session.scalars(
                select(CompanySource).where(CompanySource.company_id == company.id)
            ).all()
        )
        all_urls = [s.source_url for s in sources if s.source_url]

        latest_audit = self._session.scalar(
            select(WebsiteAudit)
            .where(
                WebsiteAudit.company_id == company.id,
                WebsiteAudit.audit_status.in_(("completed", "partial")),
            )
            .order_by(WebsiteAudit.audited_at.desc())
        )
        confirmed_issues: list[str] = []
        if latest_audit and isinstance(latest_audit.issues_json, list):
            confirmed_issues = [
                str(i.get("title") or "")
                for i in latest_audit.issues_json
                if isinstance(i, dict) and i.get("status") == "confirmed_issue"
            ]

        opps = list(
            self._session.scalars(
                select(PublicOpportunity).where(
                    PublicOpportunity.company_id == company.id,
                    PublicOpportunity.verification_status.in_(("confirmed_evidence", "inferred_opportunity")),
                )
            ).all()
        )
        verified_new_sig = bool(
            self._session.scalar(
                select(OpportunitySignal.id).where(
                    OpportunitySignal.company_id == company.id,
                    OpportunitySignal.category == "newly_established",
                    OpportunitySignal.is_verified.is_(True),
                    OpportunitySignal.is_active.is_(True),
                )
            )
        )
        contacts = list(
            self._session.scalars(
                select(BusinessContact).where(BusinessContact.company_id == company.id)
            ).all()
        )
        has_email = bool(
            company.public_contact_email
            or any(c.contact_type in {"general_email", "sales_email", "inquiry_email"} for c in contacts)
        )
        has_phone = bool(
            company.public_phone
            or any(c.contact_type == "business_phone" for c in contacts)
        )

        timestamps: list[datetime] = []
        if company.last_seen_at:
            timestamps.append(company.last_seen_at)
        if company.discovered_at:
            timestamps.append(company.discovered_at)
        if latest_audit:
            timestamps.append(latest_audit.audited_at)
        for s in sources:
            timestamps.append(s.fetched_at)
        latest_ev = max(timestamps) if timestamps else None

        breakdown = compute_opportunity_fit_score(
            website_url=company.website_url,
            website_status=company.website_status,
            checked_source_count=len(sources),
            confirmed_audit_issues=confirmed_issues,
            audit_health_score=latest_audit.overall_health_score if latest_audit else None,
            audit_source_url=latest_audit.source_url if latest_audit else None,
            has_https=latest_audit.has_https if latest_audit else None,
            mobile_friendly=latest_audit.mobile_friendly if latest_audit else None,
            incorporated_date=company.incorporated_date,
            verified_new_signal=verified_new_sig,
            verified_hiring_or_expansion_signals=[o.title for o in opps],
            hiring_source_urls=[o.source_url for o in opps if o.source_url],
            industry=company.industry,
            has_public_email=has_email,
            has_public_phone=has_phone,
            contact_source_urls=[s.source_url for s in sources[:3] if s.source_url],
            last_evidence_at=latest_ev,
            all_source_urls=all_urls,
        )
        return breakdown.to_dict()

    def save_to_crm(self, company_ids: list[str], *, actor: str = "local_user") -> dict[str, Any]:
        saved_count = 0
        already_saved = 0
        missing_ids: list[str] = []

        for cid in dict.fromkeys(company_ids):
            company = self._session.get(Company, cid)
            if company is None:
                missing_ids.append(cid)
                continue
            if company.saved_to_crm:
                already_saved += 1
                continue
            company.saved_to_crm = True
            if company.crm_stage == "new":
                company.crm_stage = "reviewing"
            saved_count += 1
            self._session.add(
                AuditLog(
                    actor=actor,
                    action="company.saved_to_crm",
                    entity_type="company",
                    entity_id=company.id,
                    details_json={"legal_name": company.legal_name, "is_mock": company.is_mock},
                    is_mock=company.is_mock,
                )
            )

        self._session.commit()
        return {
            "saved_count": saved_count,
            "already_saved_count": already_saved,
            "missing_ids": missing_ids,
        }

    def get_stats(self) -> dict[str, Any]:
        real_filter = Company.is_mock.is_(False)
        total_real = int(self._session.scalar(select(func.count()).select_from(Company).where(real_filter)) or 0)
        total_mock = int(self._session.scalar(select(func.count()).select_from(Company).where(Company.is_mock.is_(True))) or 0)
        with_website = int(self._session.scalar(select(func.count()).select_from(Company).where(real_filter, Company.website_url.is_not(None))) or 0)
        with_email = int(self._session.scalar(select(func.count()).select_from(Company).where(real_filter, Company.public_contact_email.is_not(None))) or 0)
        with_phone = int(self._session.scalar(select(func.count()).select_from(Company).where(real_filter, Company.public_phone.is_not(None))) or 0)
        with_contact = int(
            self._session.scalar(
                select(func.count())
                .select_from(Company)
                .where(
                    real_filter,
                    or_(
                        Company.public_phone.is_not(None),
                        Company.public_contact_email.is_not(None),
                    ),
                )
            )
            or 0
        )
        with_coords = int(
            self._session.scalar(
                select(func.count())
                .select_from(Company)
                .where(
                    real_filter,
                    Company.latitude.is_not(None),
                    Company.longitude.is_not(None),
                )
            )
            or 0
        )
        saved_crm = int(
            self._session.scalar(
                select(func.count())
                .select_from(Company)
                .where(real_filter, Company.saved_to_crm.is_(True))
            )
            or 0
        )
        cached_queries = int(self._session.scalar(select(func.count()).select_from(HttpCache)) or 0)
        scans = list(
            self._session.scalars(
                select(ScanJob)
                .where(ScanJob.scan_type == "osm")
                .order_by(ScanJob.created_at.desc())
                .limit(5)
            ).all()
        )
        return {
            "total_real_businesses": total_real,
            "total_mock_businesses": total_mock,
            "with_website": with_website,
            "website_not_found": max(0, total_real - with_website),
            "with_contact_info": with_contact,
            "with_email": with_email,
            "with_phone": with_phone,
            "with_coordinates": with_coords,
            "saved_to_crm": saved_crm,
            "cached_queries": cached_queries,
            "recent_scans": [
                {
                    "id": s.id,
                    "status": s.status,
                    "items_fetched": s.items_fetched,
                    "companies_created": s.companies_created,
                    "duplicates_merged": s.duplicates_merged,
                    "query_params": s.query_params,
                    "finished_at": s.finished_at.isoformat() if s.finished_at else None,
                    "error_message": s.error_message,
                }
                for s in scans
            ],
        }
