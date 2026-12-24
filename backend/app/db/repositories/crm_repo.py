"""Repository for Phase 8 CRM & Smart Outreach Management.

Integrates cleanly with Phases 1-7:
- Links 1:1 to `companies` (unique `company_id` prevents duplicate CRM leads).
- Pulls verified Opportunity Radar scores, Website Audit issues, Public Opportunities,
  and Business Contacts (Phase 7) without fabricating any facts.
- Maps the 10 CRM pipeline stages back to `companies.crm_stage` safely.
- Enforces consent verification before approving any outreach draft.
- NEVER sends emails automatically.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AuditLog,
    BusinessContact,
    CommunicationEvent,
    Company,
    CompanySource,
    ContactSource,
    CrmLead,
    FollowUpTask,
    LeadNote,
    LeadStatusHistory,
    OpportunityScore,
    OutreachDraft,
    PublicOpportunity,
    WebsiteAudit,
)
from app.db.models.crm import CRM_PIPELINE_STAGES
from app.db.repositories.company_repo import extract_domain, normalize_company_name
from app.services.outreach.provider import DraftContext
from app.services.outreach.templates import TemplateOutreachProvider

_COMPANY_STAGE_MAP = {
    "new": "new",
    "researching": "reviewing",
    "qualified": "qualified",
    "contacted": "contacted",
    "follow_up_required": "contacted",
    "interested": "contacted",
    "proposal_sent": "draft_ready",
    "negotiation": "draft_ready",
    "converted": "won",
    "lost": "lost",
}

_EMAIL_TYPES = ("sales_email", "inquiry_email", "general_email")


class CrmDuplicateError(ValueError):
    """Raised when attempting to create a duplicate CRM lead for an existing company."""


class CrmValidationError(ValueError):
    """Raised on invalid CRM or outreach approval operations."""


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _clean_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in tags:
        t = raw.strip()
        if not t:
            continue
        low = t.lower()
        if low in seen:
            continue
        seen.add(low)
        cleaned.append(t[:40])
    return cleaned[:20]


class CrmRepository:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._template_provider = TemplateOutreachProvider()

    # --- Internal helpers ---

    def _log_comm(
        self,
        lead: CrmLead,
        event_type: str,
        summary: str,
        details: dict[str, Any] | None = None,
        actor: str = "local_user",
    ) -> None:
        self._session.add(
            CommunicationEvent(
                lead_id=lead.id,
                company_id=lead.company_id,
                event_type=event_type,
                summary=summary[:500],
                details_json=details,
                actor=actor,
            )
        )

    def _sync_next_follow_up(self, lead: CrmLead) -> None:
        earliest = self._session.scalar(
            select(func.min(FollowUpTask.due_at)).where(
                FollowUpTask.lead_id == lead.id,
                FollowUpTask.status == "pending",
            )
        )
        lead.next_follow_up_at = _ensure_utc(earliest)

    def _sync_company_stage(self, company: Company, crm_status: str) -> None:
        company.crm_stage = _COMPANY_STAGE_MAP.get(crm_status, "reviewing")
        company.saved_to_crm = True

    def _gather_verified_facts(self, company: Company) -> DraftContext:
        """Assemble strictly verified website & public opportunity observations for a company."""
        observations: list[str] = []
        requirements: list[str] = []
        source_urls: list[str] = []

        # Latest completed/partial website audit
        audit = self._session.scalar(
            select(WebsiteAudit)
            .where(
                WebsiteAudit.company_id == company.id,
                WebsiteAudit.audit_status.in_(("completed", "partial")),
            )
            .order_by(WebsiteAudit.audited_at.desc())
        )
        if audit is not None:
            if audit.source_url:
                source_urls.append(audit.source_url)
            if audit.has_https is False:
                observations.append("Site currently loads over plain HTTP without HTTPS.")
            if audit.mobile_friendly is False:
                observations.append("Mobile viewport/responsiveness issues were detected.")
            if audit.broken_links_count and audit.broken_links_count > 0:
                observations.append(
                    f"{audit.broken_links_count} broken internal link(s) were observed during our check."
                )
            if isinstance(audit.issues_json, list):
                for issue in audit.issues_json:
                    if not isinstance(issue, dict):
                        continue
                    if issue.get("status") != "confirmed_issue":
                        continue
                    title = str(issue.get("title") or "").strip()
                    if title and title not in observations and len(observations) < 4:
                        observations.append(title)

        # Latest active, non-expired public opportunities
        opps = list(
            self._session.scalars(
                select(PublicOpportunity)
                .where(
                    PublicOpportunity.company_id == company.id,
                    PublicOpportunity.verification_status.in_(
                        ("confirmed_evidence", "inferred_opportunity")
                    ),
                )
                .order_by(PublicOpportunity.discovered_at.desc())
                .limit(3)
            ).all()
        )
        for opp in opps:
            if opp.source_url and opp.source_url not in source_urls:
                source_urls.append(opp.source_url)
            requirements.append(f"{opp.title} (source: {opp.source_name})")

        # Primary company source URL if none yet
        comp_src = self._session.scalar(
            select(CompanySource)
            .where(CompanySource.company_id == company.id)
            .order_by(CompanySource.fetched_at.desc())
        )
        if comp_src and comp_src.source_url not in source_urls:
            source_urls.append(comp_src.source_url)

        return DraftContext(
            company_name=company.legal_name,
            industry=company.industry,
            city=company.city or None,
            country=company.country or None,
            website_url=company.website_url,
            website_observations=observations[:4],
            public_requirements=requirements[:3],
            source_urls=source_urls[:8],
        )

    def _serialize_lead(self, lead: CrmLead) -> dict[str, Any]:
        draft_count = int(
            self._session.scalar(
                select(func.count(OutreachDraft.id)).where(OutreachDraft.crm_lead_id == lead.id)
            )
            or 0
        )
        pending_follow_ups = int(
            self._session.scalar(
                select(func.count(FollowUpTask.id)).where(
                    FollowUpTask.lead_id == lead.id,
                    FollowUpTask.status == "pending",
                )
            )
            or 0
        )
        return {
            "id": lead.id,
            "company_id": lead.company_id,
            "company_name": lead.company_name,
            "industry": lead.industry,
            "website_url": lead.website_url,
            "country": lead.country,
            "city": lead.city,
            "business_email": lead.business_email,
            "business_phone": lead.business_phone,
            "contact_source": lead.contact_source,
            "lead_source": lead.lead_source,
            "opportunity_score": lead.opportunity_score,
            "opportunity_evidence": lead.opportunity_evidence,
            "status": lead.status,
            "priority": lead.priority,
            "tags": list(lead.tags or []),
            "notes": lead.notes,
            "is_archived": lead.is_archived,
            "is_mock": lead.is_mock,
            "last_contacted_at": lead.last_contacted_at,
            "next_follow_up_at": lead.next_follow_up_at,
            "converted_at": lead.converted_at,
            "lost_reason": lead.lost_reason,
            "draft_count": draft_count,
            "pending_follow_ups": pending_follow_ups,
            "created_at": lead.created_at,
            "updated_at": lead.updated_at,
        }

    def _serialize_follow_up(self, task: FollowUpTask, *, now: datetime, company_name: str | None = None) -> dict[str, Any]:
        due = _ensure_utc(task.due_at)
        is_overdue = bool(task.status == "pending" and due is not None and due < now)
        if company_name is None:
            lead = self._session.get(CrmLead, task.lead_id)
            company_name = lead.company_name if lead else None
        return {
            "id": task.id,
            "lead_id": task.lead_id,
            "company_id": task.company_id,
            "company_name": company_name,
            "title": task.title,
            "due_at": task.due_at,
            "status": task.status,
            "notes": task.notes,
            "completed_at": task.completed_at,
            "is_overdue": is_overdue,
            "created_at": task.created_at,
        }

    def _build_lead_from_company(
        self,
        company: Company,
        *,
        lead_source: str,
        status: str,
        priority: str,
    ) -> CrmLead:
        # Best business email & phone from Phase 7 contacts, falling back to Company fields.
        best_email = self._session.scalar(
            select(BusinessContact)
            .where(
                BusinessContact.company_id == company.id,
                BusinessContact.contact_type.in_(_EMAIL_TYPES),
                BusinessContact.verification_status != "outdated",
            )
            .order_by(BusinessContact.is_preferred.desc(), BusinessContact.discovered_at.asc())
        )
        best_phone = self._session.scalar(
            select(BusinessContact)
            .where(
                BusinessContact.company_id == company.id,
                BusinessContact.contact_type == "business_phone",
                BusinessContact.verification_status != "outdated",
            )
            .order_by(BusinessContact.is_preferred.desc(), BusinessContact.discovered_at.asc())
        )

        contact_source_url: str | None = None
        if best_email is not None:
            src = self._session.scalar(
                select(ContactSource).where(ContactSource.contact_id == best_email.id)
            )
            if src:
                contact_source_url = src.source_url
        if contact_source_url is None:
            comp_src = self._session.scalar(
                select(CompanySource)
                .where(CompanySource.company_id == company.id)
                .order_by(CompanySource.fetched_at.desc())
            )
            if comp_src:
                contact_source_url = comp_src.source_url

        latest_score = self._session.scalar(
            select(OpportunityScore)
            .where(OpportunityScore.company_id == company.id)
            .order_by(OpportunityScore.calculated_at.desc())
        )

        lead = CrmLead(
            company_id=company.id,
            company_name=company.legal_name,
            industry=company.industry,
            website_url=company.website_url,
            country=company.country,
            city=company.city,
            business_email=best_email.contact_value if best_email else company.public_contact_email,
            business_phone=best_phone.contact_value if best_phone else company.public_phone,
            contact_source=contact_source_url,
            lead_source=lead_source,
            opportunity_score=latest_score.total_score if latest_score else None,
            opportunity_evidence=latest_score.summary_text if latest_score else None,
            status=status,
            priority=priority,
            tags=[],
            notes=company.notes,
            is_archived=False,
            is_mock=company.is_mock,
            last_contacted_at=company.contacted_at,
        )
        self._session.add(lead)
        self._session.flush()
        self._sync_company_stage(company, status)

        self._session.add(
            LeadStatusHistory(
                lead_id=lead.id,
                previous_status=None,
                new_status=status,
                note=f"Lead imported into CRM from {lead_source}.",
            )
        )
        self._log_comm(
            lead,
            "lead_created",
            f"Lead created from {lead_source} for {company.legal_name}.",
            {"lead_source": lead_source, "score": lead.opportunity_score},
        )
        return lead

    # --- Dashboard ---

    def get_dashboard(self, *, data_type: str = "all") -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        upcoming_cutoff = now + timedelta(days=7)

        stmt = select(CrmLead).where(CrmLead.is_archived.is_(False))
        if data_type == "real":
            stmt = stmt.where(CrmLead.is_mock.is_(False))
        elif data_type == "mock":
            stmt = stmt.where(CrmLead.is_mock.is_(True))
        leads = list(self._session.scalars(stmt).all())

        lead_ids = [l.id for l in leads]
        lead_names = {l.id: l.company_name for l in leads}

        status_counts: Counter[str] = Counter(l.status for l in leads)
        industry_counts: Counter[str] = Counter(l.industry or "Unspecified" for l in leads)
        country_counts: Counter[str] = Counter(l.country or "Unspecified" for l in leads)
        monthly_counts: Counter[str] = Counter()
        for l in leads:
            dt = _ensure_utc(l.created_at)
            if dt is not None:
                monthly_counts[dt.strftime("%Y-%m")] += 1

        total = len(leads)
        converted = status_counts.get("converted", 0)
        lost = status_counts.get("lost", 0)
        conversion_rate = round((converted / total) * 100.0, 1) if total > 0 else 0.0

        overdue_tasks: list[dict[str, Any]] = []
        upcoming_tasks: list[dict[str, Any]] = []
        if lead_ids:
            pending_tasks = list(
                self._session.scalars(
                    select(FollowUpTask)
                    .where(
                        FollowUpTask.lead_id.in_(lead_ids),
                        FollowUpTask.status == "pending",
                    )
                    .order_by(FollowUpTask.due_at.asc())
                ).all()
            )
            for t in pending_tasks:
                due = _ensure_utc(t.due_at)
                serialized = self._serialize_follow_up(t, now=now, company_name=lead_names.get(t.lead_id))
                if due is not None and due < now:
                    overdue_tasks.append(serialized)
                elif due is not None and due <= upcoming_cutoff:
                    upcoming_tasks.append(serialized)

        return {
            "total_leads": total,
            "new_leads": status_counts.get("new", 0),
            "qualified_leads": status_counts.get("qualified", 0),
            "contacted_leads": status_counts.get("contacted", 0),
            "interested_leads": status_counts.get("interested", 0),
            "follow_ups_due": len(overdue_tasks) + len(upcoming_tasks),
            "converted_clients": converted,
            "lost_opportunities": lost,
            "conversion_rate": conversion_rate,
            "leads_by_industry": [
                {"label": k, "count": v}
                for k, v in industry_counts.most_common(10)
            ],
            "leads_by_country": [
                {"label": k, "count": v}
                for k, v in country_counts.most_common(10)
            ],
            "leads_by_status": [
                {"label": st, "count": status_counts.get(st, 0)}
                for st in CRM_PIPELINE_STAGES
            ],
            "monthly_discovery": [
                {"label": m, "count": monthly_counts[m]}
                for m in sorted(monthly_counts.keys())
            ],
            "overdue_follow_ups": overdue_tasks[:10],
            "upcoming_follow_ups": upcoming_tasks[:10],
        }

    # --- Lead CRUD & Import ---

    def create_manual_lead(self, payload: dict[str, Any]) -> dict[str, Any]:
        company_name = str(payload["company_name"]).strip()
        country = str(payload.get("country") or "").strip()
        city = str(payload.get("city") or "").strip()
        norm_name = normalize_company_name(company_name)
        is_mock = bool(payload.get("is_mock", False))

        # Reuse matching company if exists (respecting MOCK separation), otherwise create it.
        company = self._session.scalar(
            select(Company).where(
                Company.normalized_name == norm_name,
                Company.country == country,
                Company.city == city,
                Company.is_mock.is_(is_mock),
            )
        )
        if company is not None:
            existing_lead = self._session.scalar(
                select(CrmLead).where(CrmLead.company_id == company.id)
            )
            if existing_lead is not None:
                raise CrmDuplicateError(
                    f"A CRM lead already exists for '{company.legal_name}' in {city}, {country}."
                )
        else:
            company = Company(
                legal_name=company_name,
                normalized_name=norm_name,
                industry=payload.get("industry"),
                country=country,
                city=city,
                website_url=payload.get("website_url"),
                website_domain=extract_domain(payload.get("website_url")),
                website_status="unchecked",
                public_contact_email=payload.get("business_email"),
                public_phone=payload.get("business_phone"),
                crm_stage=_COMPANY_STAGE_MAP.get(payload.get("status", "new"), "new"),
                saved_to_crm=True,
                is_mock=is_mock,
                notes=payload.get("notes"),
                discovered_at=datetime.now(timezone.utc),
            )
            self._session.add(company)
            self._session.flush()

        status_val = str(payload.get("status") or "new")
        lead = CrmLead(
            company_id=company.id,
            company_name=company_name,
            industry=payload.get("industry"),
            website_url=payload.get("website_url"),
            country=country,
            city=city,
            business_email=payload.get("business_email"),
            business_phone=payload.get("business_phone"),
            contact_source=payload.get("contact_source"),
            lead_source=str(payload.get("lead_source") or "manual"),
            opportunity_score=payload.get("opportunity_score"),
            opportunity_evidence=payload.get("opportunity_evidence"),
            status=status_val,
            priority=str(payload.get("priority") or "medium"),
            tags=_clean_tags(payload.get("tags")),
            notes=payload.get("notes"),
            is_archived=False,
            is_mock=is_mock,
            next_follow_up_at=_ensure_utc(payload.get("next_follow_up_at")),
            converted_at=datetime.now(timezone.utc) if status_val == "converted" else None,
        )
        self._session.add(lead)
        self._session.flush()
        self._sync_company_stage(company, status_val)

        self._session.add(
            LeadStatusHistory(
                lead_id=lead.id,
                previous_status=None,
                new_status=status_val,
                note="Lead created manually.",
            )
        )
        self._log_comm(lead, "lead_created", f"Manual CRM lead created for {company_name}.")

        if lead.next_follow_up_at is not None:
            self._session.add(
                FollowUpTask(
                    lead_id=lead.id,
                    company_id=company.id,
                    title=f"Follow up with {company_name}",
                    due_at=lead.next_follow_up_at,
                    status="pending",
                    notes="Initial follow-up scheduled during lead creation.",
                )
            )
            self._log_comm(lead, "follow_up_scheduled", f"Initial follow-up scheduled for {lead.next_follow_up_at.date()}.")

        self._session.add(
            AuditLog(
                actor="local_user",
                action="crm.lead_created",
                entity_type="crm_lead",
                entity_id=lead.id,
                is_mock=is_mock,
                details_json={"company_name": company_name, "status": status_val},
            )
        )
        self._session.commit()
        return self._serialize_lead(lead)

    def import_companies(
        self,
        company_ids: list[str],
        *,
        lead_source: str = "radar",
        default_status: str = "new",
        default_priority: str = "medium",
    ) -> dict[str, Any]:
        imported_ids: list[str] = []
        skipped_dup = 0
        missing: list[str] = []

        for cid in dict.fromkeys(company_ids):
            company = self._session.get(Company, cid)
            if company is None:
                missing.append(cid)
                continue
            existing = self._session.scalar(
                select(CrmLead).where(CrmLead.company_id == company.id)
            )
            if existing is not None:
                skipped_dup += 1
                continue
            lead = self._build_lead_from_company(
                company,
                lead_source=lead_source,
                status=default_status,
                priority=default_priority,
            )
            imported_ids.append(lead.id)

        self._session.commit()
        return {
            "imported_count": len(imported_ids),
            "skipped_duplicate_count": skipped_dup,
            "missing_ids": missing,
            "imported_lead_ids": imported_ids,
        }

    def list_importable_companies(self, *, data_type: str = "all", search: str | None = None) -> dict[str, Any]:
        existing_company_ids = set(
            self._session.scalars(select(CrmLead.company_id)).all()
        )
        stmt = select(Company)
        if data_type == "real":
            stmt = stmt.where(Company.is_mock.is_(False))
        elif data_type == "mock":
            stmt = stmt.where(Company.is_mock.is_(True))
        companies = list(self._session.scalars(stmt.order_by(Company.created_at.desc())).all())

        q = search.strip().lower() if search and search.strip() else None
        items: list[dict[str, Any]] = []
        for c in companies:
            if c.id in existing_company_ids:
                continue
            if q and q not in f"{c.legal_name} {c.industry or ''} {c.city} {c.country}".lower():
                continue
            score = self._session.scalar(
                select(OpportunityScore)
                .where(OpportunityScore.company_id == c.id)
                .order_by(OpportunityScore.calculated_at.desc())
            )
            items.append(
                {
                    "company_id": c.id,
                    "company_name": c.legal_name,
                    "industry": c.industry,
                    "country": c.country,
                    "city": c.city,
                    "website_url": c.website_url,
                    "public_email": c.public_contact_email,
                    "public_phone": c.public_phone,
                    "radar_score": score.total_score if score else None,
                    "radar_tier": score.priority_tier if score else None,
                    "is_mock": c.is_mock,
                    "saved_to_crm": c.saved_to_crm,
                }
            )
        items.sort(key=lambda x: (x["radar_score"] or -1, x["company_name"].lower()), reverse=True)
        return {"items": items[:150], "total": len(items)}

    def list_leads(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        country: str | None = None,
        city: str | None = None,
        industry: str | None = None,
        tag: str | None = None,
        follow_up: str | None = None,
        include_archived: bool = False,
        data_type: str = "all",
        sort_by: str = "updated_desc",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        stmt = select(CrmLead)
        if not include_archived:
            stmt = stmt.where(CrmLead.is_archived.is_(False))
        if data_type == "real":
            stmt = stmt.where(CrmLead.is_mock.is_(False))
        elif data_type == "mock":
            stmt = stmt.where(CrmLead.is_mock.is_(True))
        leads = list(self._session.scalars(stmt).all())

        countries = sorted({l.country for l in leads if l.country})
        cities = sorted({l.city for l in leads if l.city})
        industries = sorted({l.industry for l in leads if l.industry})
        tags_all = sorted({t for l in leads for t in (l.tags or [])})

        now = datetime.now(timezone.utc)
        week_end = now + timedelta(days=7)
        q = search.strip().lower() if search and search.strip() else None
        tag_low = tag.strip().lower() if tag and tag.strip() else None

        filtered: list[CrmLead] = []
        for l in leads:
            if status and l.status != status:
                continue
            if priority and l.priority != priority:
                continue
            if country and l.country.lower() != country.lower():
                continue
            if city and l.city.lower() != city.lower():
                continue
            if industry and (l.industry or "").lower() != industry.lower():
                continue
            if tag_low and not any(t.lower() == tag_low for t in (l.tags or [])):
                continue
            if follow_up == "overdue":
                due = _ensure_utc(l.next_follow_up_at)
                if due is None or due >= now:
                    continue
            elif follow_up == "upcoming":
                due = _ensure_utc(l.next_follow_up_at)
                if due is None or due < now or due > week_end:
                    continue
            elif follow_up == "none" and l.next_follow_up_at is not None:
                continue
            if q:
                hay = " ".join(
                    [
                        l.company_name,
                        l.industry or "",
                        l.country,
                        l.city,
                        l.business_email or "",
                        l.business_phone or "",
                        " ".join(l.tags or []),
                    ]
                ).lower()
                if q not in hay:
                    continue
            filtered.append(l)

        min_dt = datetime(1970, 1, 1, tzinfo=timezone.utc)
        max_dt = datetime(2999, 1, 1, tzinfo=timezone.utc)
        if sort_by == "created_desc":
            filtered.sort(key=lambda x: _ensure_utc(x.created_at) or min_dt, reverse=True)
        elif sort_by == "score_desc":
            filtered.sort(key=lambda x: (x.opportunity_score if x.opportunity_score is not None else -1), reverse=True)
        elif sort_by == "follow_up_asc":
            filtered.sort(key=lambda x: _ensure_utc(x.next_follow_up_at) or max_dt)
        elif sort_by == "company_name":
            filtered.sort(key=lambda x: x.company_name.lower())
        else:
            filtered.sort(key=lambda x: _ensure_utc(x.updated_at) or min_dt, reverse=True)

        total = len(filtered)
        page = filtered[offset : offset + limit]
        return {
            "items": [self._serialize_lead(l) for l in page],
            "total": total,
            "limit": limit,
            "offset": offset,
            "filters": {
                "countries": countries,
                "cities": cities,
                "industries": industries,
                "tags": tags_all,
            },
        }

    def get_lead(self, lead_id: str) -> CrmLead | None:
        return self._session.get(CrmLead, lead_id)

    def get_lead_detail(self, lead: CrmLead) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        company = self._session.get(Company, lead.company_id)
        base = self._serialize_lead(lead)

        history = list(
            self._session.scalars(
                select(LeadStatusHistory)
                .where(LeadStatusHistory.lead_id == lead.id)
                .order_by(LeadStatusHistory.changed_at.desc())
            ).all()
        )
        tasks = list(
            self._session.scalars(
                select(FollowUpTask)
                .where(FollowUpTask.lead_id == lead.id)
                .order_by(FollowUpTask.due_at.asc())
            ).all()
        )
        notes = list(
            self._session.scalars(
                select(LeadNote)
                .where(LeadNote.lead_id == lead.id)
                .order_by(LeadNote.created_at.desc())
            ).all()
        )
        drafts = list(
            self._session.scalars(
                select(OutreachDraft)
                .where(OutreachDraft.crm_lead_id == lead.id)
                .order_by(OutreachDraft.version_number.desc(), OutreachDraft.created_at.desc())
            ).all()
        )
        events = list(
            self._session.scalars(
                select(CommunicationEvent)
                .where(CommunicationEvent.lead_id == lead.id)
                .order_by(CommunicationEvent.occurred_at.desc())
            ).all()
        )

        facts_ctx = self._gather_verified_facts(company) if company else DraftContext(company_name=lead.company_name)
        return {
            **base,
            "status_history": history,
            "follow_up_tasks": [self._serialize_follow_up(t, now=now, company_name=lead.company_name) for t in tasks],
            "lead_notes": notes,
            "drafts": drafts,
            "communication_events": events,
            "available_facts": {
                "website_observations": facts_ctx.website_observations,
                "public_requirements": facts_ctx.public_requirements,
                "source_urls": facts_ctx.source_urls,
            },
        }

    def update_lead(self, lead: CrmLead, payload: dict[str, Any]) -> dict[str, Any]:
        company = self._session.get(Company, lead.company_id)
        contact_changed = False
        updated_fields: list[str] = []

        for field in (
            "company_name",
            "industry",
            "website_url",
            "country",
            "city",
            "business_email",
            "business_phone",
            "contact_source",
            "opportunity_score",
            "opportunity_evidence",
            "priority",
            "notes",
        ):
            if field in payload and payload[field] is not None:
                val = payload[field]
                if getattr(lead, field) != val:
                    setattr(lead, field, val)
                    updated_fields.append(field)
                    if field in {"business_email", "business_phone", "contact_source"}:
                        contact_changed = True
                    if company is not None:
                        if field == "company_name":
                            company.legal_name = val
                        elif field == "industry":
                            company.industry = val
                        elif field == "website_url":
                            company.website_url = val
                            company.website_domain = extract_domain(val)
                        elif field == "business_email":
                            company.public_contact_email = val
                        elif field == "business_phone":
                            company.public_phone = val
                        elif field == "notes":
                            company.notes = val

        if "tags" in payload and payload["tags"] is not None:
            lead.tags = _clean_tags(payload["tags"])
            updated_fields.append("tags")

        if "next_follow_up_at" in payload and payload["next_follow_up_at"] is not None:
            lead.next_follow_up_at = _ensure_utc(payload["next_follow_up_at"])
            updated_fields.append("next_follow_up_at")

        if "is_archived" in payload and payload["is_archived"] is not None:
            new_arch = bool(payload["is_archived"])
            if new_arch != lead.is_archived:
                lead.is_archived = new_arch
                self._log_comm(
                    lead,
                    "lead_archived" if new_arch else "lead_restored",
                    "Lead archived." if new_arch else "Lead restored from archive.",
                )

        if contact_changed:
            self._log_comm(lead, "contact_updated", f"Contact details updated ({', '.join(f for f in updated_fields if 'business_' in f or f == 'contact_source')}).")
        elif updated_fields:
            self._log_comm(lead, "lead_updated", f"Lead updated: {', '.join(updated_fields)}.")

        self._session.commit()
        return self._serialize_lead(lead)

    def change_status(
        self,
        lead: CrmLead,
        new_status: str,
        *,
        note: str | None = None,
        lost_reason: str | None = None,
    ) -> dict[str, Any]:
        prev = lead.status
        if new_status == prev and not note:
            return self._serialize_lead(lead)

        lead.status = new_status
        now = datetime.now(timezone.utc)
        if new_status == "converted":
            lead.converted_at = now
        elif new_status == "lost" and lost_reason:
            lead.lost_reason = lost_reason.strip()
        elif new_status == "contacted":
            lead.last_contacted_at = lead.last_contacted_at or now

        company = self._session.get(Company, lead.company_id)
        if company is not None:
            self._sync_company_stage(company, new_status)

        self._session.add(
            LeadStatusHistory(
                lead_id=lead.id,
                previous_status=prev,
                new_status=new_status,
                note=note or lost_reason,
            )
        )
        self._log_comm(
            lead,
            "status_changed",
            f"Stage moved from {prev} to {new_status}." + (f" ({note})" if note else ""),
            {"previous_status": prev, "new_status": new_status},
        )
        if new_status == "proposal_sent":
            self._log_comm(lead, "proposal_sent", note or f"Proposal marked sent for {lead.company_name}.")
        elif new_status == "converted":
            self._log_comm(lead, "deal_converted", note or f"{lead.company_name} converted to client!")
        elif new_status == "lost":
            self._log_comm(lead, "deal_lost", lost_reason or note or f"Opportunity marked lost for {lead.company_name}.")

        self._session.commit()
        return self._serialize_lead(lead)

    def archive_or_delete(self, lead: CrmLead, *, permanent: bool = False) -> str:
        if permanent:
            lead_id = lead.id
            self._session.delete(lead)
            self._session.commit()
            return f"Lead {lead_id} permanently deleted."
        lead.is_archived = True
        self._log_comm(lead, "lead_archived", "Lead safely archived.")
        self._session.commit()
        return f"Lead {lead.id} safely archived."

    # --- Notes ---

    def add_note(self, lead: CrmLead, content: str) -> LeadNote:
        note = LeadNote(lead_id=lead.id, content=content.strip(), author="local_user")
        self._session.add(note)
        self._log_comm(lead, "note_added", f"Note added: {content.strip()[:120]}")
        self._session.commit()
        return note

    # --- Follow-ups ---

    def list_follow_ups(self, *, data_type: str = "all", status: str | None = "pending") -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        stmt = select(FollowUpTask).join(CrmLead, FollowUpTask.lead_id == CrmLead.id).where(CrmLead.is_archived.is_(False))
        if data_type == "real":
            stmt = stmt.where(CrmLead.is_mock.is_(False))
        elif data_type == "mock":
            stmt = stmt.where(CrmLead.is_mock.is_(True))
        if status:
            stmt = stmt.where(FollowUpTask.status == status)
        tasks = list(self._session.scalars(stmt.order_by(FollowUpTask.due_at.asc())).all())
        serialized = [self._serialize_follow_up(t, now=now) for t in tasks]
        return {
            "overdue": [s for s in serialized if s["is_overdue"]],
            "upcoming": [s for s in serialized if not s["is_overdue"] and s["status"] == "pending"],
            "all": serialized,
        }

    def schedule_follow_up(self, lead: CrmLead, *, title: str, due_at: datetime, notes: str | None = None) -> dict[str, Any]:
        due_utc = _ensure_utc(due_at)
        assert due_utc is not None
        task = FollowUpTask(
            lead_id=lead.id,
            company_id=lead.company_id,
            title=title.strip(),
            due_at=due_utc,
            status="pending",
            notes=notes.strip() if notes else None,
        )
        self._session.add(task)
        self._session.flush()
        self._sync_next_follow_up(lead)
        self._log_comm(
            lead,
            "follow_up_scheduled",
            f"Follow-up scheduled: '{task.title}' due {due_utc.strftime('%Y-%m-%d %H:%M UTC')}.",
            {"task_id": task.id, "due_at": due_utc.isoformat()},
        )
        self._session.commit()
        return self._serialize_follow_up(task, now=datetime.now(timezone.utc), company_name=lead.company_name)

    def update_follow_up(
        self,
        task: FollowUpTask,
        *,
        title: str | None = None,
        due_at: datetime | None = None,
        status: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        lead = self._session.get(CrmLead, task.lead_id)
        if title is not None:
            task.title = title.strip()
        if due_at is not None:
            task.due_at = _ensure_utc(due_at)  # type: ignore[assignment]
        if notes is not None:
            task.notes = notes.strip() or None
        if status is not None and status != task.status:
            task.status = status
            if status == "completed":
                task.completed_at = datetime.now(timezone.utc)
                if lead is not None:
                    self._log_comm(lead, "follow_up_completed", f"Completed follow-up: '{task.title}'.")
            elif status == "pending":
                task.completed_at = None

        if lead is not None:
            self._sync_next_follow_up(lead)
        self._session.commit()
        return self._serialize_follow_up(
            task,
            now=datetime.now(timezone.utc),
            company_name=lead.company_name if lead else None,
        )

    # --- Outreach Drafts ---

    def generate_draft(
        self,
        lead: CrmLead,
        *,
        template_key: str,
        custom_note: str | None = None,
        recipient_address: str | None = None,
        save: bool = False,
    ) -> dict[str, Any]:
        company = self._session.get(Company, lead.company_id)
        base_ctx = self._gather_verified_facts(company) if company else DraftContext(company_name=lead.company_name)
        ctx = DraftContext(
            company_name=lead.company_name,
            industry=lead.industry or base_ctx.industry,
            city=lead.city or base_ctx.city,
            country=lead.country or base_ctx.country,
            website_url=lead.website_url or base_ctx.website_url,
            website_observations=base_ctx.website_observations,
            public_requirements=base_ctx.public_requirements,
            source_urls=base_ctx.source_urls,
            custom_note=custom_note,
        )
        generated = self._template_provider.generate(template_key, ctx)
        recipient = recipient_address.strip() if recipient_address else lead.business_email

        saved_draft: OutreachDraft | None = None
        if save:
            saved_draft = self.save_draft(
                lead,
                template_key=template_key,
                recipient_address=recipient,
                subject=generated.subject,
                body=generated.body,
                generator_type="template",
                personalization_facts=generated.personalization_facts,
            )

        return {
            "template_key": generated.template_key,
            "generator_type": generated.generator_type,
            "recipient_address": recipient,
            "subject": generated.subject,
            "body": generated.body,
            "personalization_mode": generated.personalization_mode,
            "personalization_facts": generated.personalization_facts,
            "warnings": generated.warnings,
            "saved_draft": saved_draft,
        }

    def list_drafts(self, lead_id: str) -> list[OutreachDraft]:
        return list(
            self._session.scalars(
                select(OutreachDraft)
                .where(OutreachDraft.crm_lead_id == lead_id)
                .order_by(OutreachDraft.version_number.desc(), OutreachDraft.created_at.desc())
            ).all()
        )

    def save_draft(
        self,
        lead: CrmLead,
        *,
        template_key: str | None,
        recipient_address: str | None,
        subject: str,
        body: str,
        generator_type: str = "template",
        personalization_facts: dict[str, Any] | None = None,
    ) -> OutreachDraft:
        max_ver = int(
            self._session.scalar(
                select(func.coalesce(func.max(OutreachDraft.version_number), 0)).where(
                    OutreachDraft.crm_lead_id == lead.id
                )
            )
            or 0
        )
        draft = OutreachDraft(
            company_id=lead.company_id,
            crm_lead_id=lead.id,
            channel="email",
            recipient_address=(recipient_address or lead.business_email or None),
            source_url=lead.contact_source,
            template_key=template_key or "manual",
            version_number=max_ver + 1,
            personalization_facts=personalization_facts,
            subject=subject.strip()[:255],
            body=body.strip(),
            generator_type=generator_type,
            approval_status="draft",
            consent_verified=False,
            is_mock=lead.is_mock,
        )
        self._session.add(draft)
        self._session.flush()
        self._log_comm(
            lead,
            "draft_created",
            f"Saved outreach draft v{draft.version_number}: '{draft.subject}' ({draft.template_key}).",
            {"draft_id": draft.id, "version_number": draft.version_number},
        )
        self._session.commit()
        return draft

    def get_draft(self, draft_id: str) -> OutreachDraft | None:
        return self._session.get(OutreachDraft, draft_id)

    def update_draft(
        self,
        draft: OutreachDraft,
        *,
        recipient_address: str | None = None,
        subject: str | None = None,
        body: str | None = None,
        approval_status: str | None = None,
        consent_verified: bool | None = None,
        suppress_reason: str | None = None,
    ) -> OutreachDraft:
        if recipient_address is not None:
            draft.recipient_address = recipient_address.strip() or None
        if subject is not None:
            draft.subject = subject.strip()[:255]
        if body is not None:
            draft.body = body.strip()
        if consent_verified is not None:
            draft.consent_verified = consent_verified
        if suppress_reason is not None:
            draft.suppress_reason = suppress_reason.strip() or None

        if approval_status is not None:
            if approval_status == "approved" and not draft.consent_verified:
                raise CrmValidationError(
                    "Cannot approve outreach draft without verifying required permission/consent."
                )
            draft.approval_status = approval_status
            if approval_status == "approved":
                draft.approved_by = "local_user"
                draft.approved_at = datetime.now(timezone.utc)
        self._session.commit()
        return draft

    def mark_draft_manually_sent(
        self,
        draft: OutreachDraft,
        *,
        confirm_manually_sent: bool,
        sent_note: str | None = None,
        advance_status_to: str = "contacted",
    ) -> OutreachDraft:
        if not confirm_manually_sent:
            raise CrmValidationError(
                "Explicit human confirmation (confirm_manually_sent=true) is required to record an email as sent."
            )
        if draft.approval_status == "suppressed":
            raise CrmValidationError("Suppressed drafts cannot be recorded as sent.")

        now = datetime.now(timezone.utc)
        draft.marked_sent_at = now
        draft.sent_note = sent_note.strip() if sent_note else "Recorded as manually sent by user."

        lead = self._session.get(CrmLead, draft.crm_lead_id) if draft.crm_lead_id else None
        if lead is not None:
            lead.last_contacted_at = now
            company = self._session.get(Company, lead.company_id)
            if company is not None:
                company.contacted_at = now
            self._log_comm(
                lead,
                "email_sent_manual",
                f"Email manually sent (recorded by user): '{draft.subject}' to {draft.recipient_address or 'unspecified recipient'}.",
                {"draft_id": draft.id, "sent_note": draft.sent_note},
            )
            if advance_status_to in {"contacted", "proposal_sent"} and lead.status in {
                "new",
                "researching",
                "qualified",
                "follow_up_required",
                "interested",
            }:
                prev = lead.status
                lead.status = advance_status_to
                if company is not None:
                    self._sync_company_stage(company, advance_status_to)
                self._session.add(
                    LeadStatusHistory(
                        lead_id=lead.id,
                        previous_status=prev,
                        new_status=advance_status_to,
                        note=f"Updated after user recorded manual send of draft v{draft.version_number}.",
                    )
                )
                if advance_status_to == "proposal_sent":
                    self._log_comm(lead, "proposal_sent", f"Proposal marked sent (draft v{draft.version_number}).")
        self._session.commit()
        return draft
