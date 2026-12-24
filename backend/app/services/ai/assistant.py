"""High-level read-only AI orchestrator combining DB facts, OllamaClient, and safe fallbacks.

Strict architectural guarantees:
- NEVER modifies Opportunity Radar scores or company facts.
- NEVER runs SQL/commands produced by AI.
- ALWAYS logs read-only outputs in `ai_interactions` for review/history.
- Falls back cleanly to deterministic rule/template generators whenever Ollama is offline/missing.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    AiInteraction,
    BusinessContact,
    Company,
    CompanySource,
    CrmLead,
    OpportunityScore,
    OpportunitySignal,
    PublicOpportunity,
    WebsiteAudit,
)
from app.db.repositories.crm_repo import CrmRepository
from app.services.ai.fallbacks import (
    fallback_assistant_answer,
    fallback_company_analysis,
    fallback_opportunity_explanation,
    fallback_outreach_draft,
)
from app.services.ai.ollama_client import OllamaClient, OllamaError
from app.services.ai.prompts import (
    STRICT_GROUNDING_SYSTEM,
    build_assistant_chat_prompt,
    build_company_analysis_prompt,
    build_opportunity_explanation_prompt,
    build_outreach_draft_prompt,
    parse_email_draft_output,
)


def _derive_suggested_services(
    *,
    website_url: str | None,
    observations: list[str],
    public_requirements: list[str],
    recommended_service: str | None,
) -> list[str]:
    services: list[str] = []
    if recommended_service:
        services.append(recommended_service)
    if not website_url:
        services.append("Business Website Development (verify website absence first)")
    obs_text = " ".join(observations).lower()
    if "https" in obs_text or "ssl" in obs_text or "security" in obs_text:
        services.append("HTTPS / SSL Hardening & Technical Maintenance")
    if "mobile" in obs_text or "viewport" in obs_text:
        services.append("Mobile-Responsive Website Redesign")
    if "seo" in obs_text or "title" in obs_text or "meta" in obs_text or "alt" in obs_text:
        services.append("Technical SEO & On-Page Optimization")
    if "broken link" in obs_text:
        services.append("Site Audit Fixes & Ongoing Maintenance")
    req_text = " ".join(public_requirements).lower()
    if "e-commerce" in req_text or "shopify" in req_text or "store" in req_text:
        services.append("E-commerce Store Development")
    if "developer" in req_text or "software" in req_text or "react" in req_text:
        services.append("Web Application / Engineering Support")
    # Deduplicate preserving order
    return list(dict.fromkeys(services)) or ["Discovery Call & Digital Presence Review"]


def build_company_context(session: Session, company: Company) -> dict[str, Any]:
    """Assemble strictly verified, read-only facts for a single company."""
    latest_score = session.scalar(
        select(OpportunityScore)
        .where(OpportunityScore.company_id == company.id)
        .order_by(OpportunityScore.calculated_at.desc())
    )
    signals = list(
        session.scalars(
            select(OpportunitySignal)
            .where(OpportunitySignal.company_id == company.id, OpportunitySignal.is_active.is_(True))
            .order_by(OpportunitySignal.detected_at.desc())
            .limit(8)
        ).all()
    )
    latest_audit = session.scalar(
        select(WebsiteAudit)
        .where(
            WebsiteAudit.company_id == company.id,
            WebsiteAudit.audit_status.in_(("completed", "partial")),
        )
        .order_by(WebsiteAudit.audited_at.desc())
    )
    opps = list(
        session.scalars(
            select(PublicOpportunity)
            .where(PublicOpportunity.company_id == company.id)
            .order_by(PublicOpportunity.discovered_at.desc())
            .limit(5)
        ).all()
    )
    sources = list(
        session.scalars(
            select(CompanySource)
            .where(CompanySource.company_id == company.id)
            .order_by(CompanySource.fetched_at.desc())
            .limit(5)
        ).all()
    )
    contacts = list(
        session.scalars(
            select(BusinessContact)
            .where(BusinessContact.company_id == company.id)
            .limit(6)
        ).all()
    )

    observations: list[str] = []
    if latest_audit is not None:
        if latest_audit.has_https is False:
            observations.append("Site loads over plain HTTP (missing HTTPS).")
        if latest_audit.mobile_friendly is False:
            observations.append("Mobile viewport/responsiveness issue detected.")
        if latest_audit.broken_links_count and latest_audit.broken_links_count > 0:
            observations.append(f"{latest_audit.broken_links_count} broken internal link(s) detected.")
        if isinstance(latest_audit.issues_json, list):
            for issue in latest_audit.issues_json:
                if isinstance(issue, dict) and issue.get("status") == "confirmed_issue":
                    t = str(issue.get("title") or "").strip()
                    if t and t not in observations and len(observations) < 5:
                        observations.append(t)

    signal_lines = [
        f"{s.title} ({'verified' if s.is_verified else 'unverified - 0 pts'}, source: {s.source_url})"
        for s in signals
    ]
    req_lines = [
        f"{o.title} [{o.opportunity_type}] ({o.source_name})"
        for o in opps
        if o.verification_status in {"confirmed_evidence", "inferred_opportunity"}
    ]
    source_urls = list(
        dict.fromkeys(
            [s.source_url for s in sources if s.source_url]
            + [o.source_url for o in opps if o.source_url]
            + ([latest_audit.source_url] if latest_audit and latest_audit.source_url else [])
        )
    )[:10]

    suggested_services = _derive_suggested_services(
        website_url=company.website_url,
        observations=observations,
        public_requirements=req_lines,
        recommended_service=latest_score.recommended_service if latest_score else None,
    )

    return {
        "company_id": company.id,
        "company_name": company.legal_name,
        "industry": company.industry,
        "city": company.city,
        "country": company.country,
        "website_url": company.website_url,
        "website_status": company.website_status,
        "is_mock": company.is_mock,
        "radar_score": latest_score.total_score if latest_score else None,
        "radar_tier": latest_score.priority_tier if latest_score else None,
        "radar_summary": latest_score.summary_text if latest_score else None,
        "audit_health_score": latest_audit.overall_health_score if latest_audit else None,
        "website_observations": observations,
        "opportunity_signals": signal_lines,
        "public_requirements": req_lines,
        "suggested_services": suggested_services,
        "public_contacts_found": len(contacts),
        "source_urls": source_urls,
    }


def build_assistant_snapshot(
    session: Session,
    *,
    company_id: str | None = None,
    data_type: str = "all",
) -> dict[str, Any]:
    """Build a bounded, read-only database summary for the AI Research Assistant."""
    comp_filter = []
    if data_type == "real":
        comp_filter.append(Company.is_mock.is_(False))
    elif data_type == "mock":
        comp_filter.append(Company.is_mock.is_(True))

    total_companies = int(session.scalar(select(func.count(Company.id)).where(*comp_filter)) or 0)
    real_companies = int(session.scalar(select(func.count(Company.id)).where(Company.is_mock.is_(False))) or 0)
    mock_companies = int(session.scalar(select(func.count(Company.id)).where(Company.is_mock.is_(True))) or 0)
    total_audits = int(session.scalar(select(func.count(WebsiteAudit.id))) or 0)
    total_opps = int(session.scalar(select(func.count(PublicOpportunity.id))) or 0)
    total_crm = int(session.scalar(select(func.count(CrmLead.id)).where(CrmLead.is_archived.is_(False))) or 0)

    score_stmt = select(OpportunityScore).order_by(OpportunityScore.total_score.desc()).limit(8)
    if data_type == "real":
        score_stmt = select(OpportunityScore).where(OpportunityScore.is_mock.is_(False)).order_by(OpportunityScore.total_score.desc()).limit(8)
    elif data_type == "mock":
        score_stmt = select(OpportunityScore).where(OpportunityScore.is_mock.is_(True)).order_by(OpportunityScore.total_score.desc()).limit(8)

    top_scores = list(session.scalars(score_stmt).all())
    top_radar: list[dict[str, Any]] = []
    for sc in top_scores:
        c = session.get(Company, sc.company_id)
        if c is None:
            continue
        top_radar.append(
            {
                "company_name": c.legal_name,
                "industry": c.industry,
                "location": ", ".join(p for p in (c.city, c.country) if p),
                "score": sc.total_score,
                "tier": sc.priority_tier,
                "is_mock": c.is_mock,
            }
        )

    recent_opps = list(
        session.scalars(
            select(PublicOpportunity).order_by(PublicOpportunity.discovered_at.desc()).limit(6)
        ).all()
    )

    selected_ctx = None
    if company_id:
        comp = session.get(Company, company_id)
        if comp is not None:
            selected_ctx = build_company_context(session, comp)

    return {
        "total_companies": total_companies,
        "real_companies": real_companies,
        "mock_companies": mock_companies,
        "total_audits": total_audits,
        "total_opportunities": total_opps,
        "total_crm_leads": total_crm,
        "top_radar_companies": top_radar,
        "recent_opportunities": [
            {
                "company_name": o.company_name,
                "title": o.title,
                "opportunity_type": o.opportunity_type,
                "source_name": o.source_name,
                "source_url": o.source_url,
            }
            for o in recent_opps
        ],
        "selected_company": selected_ctx,
    }


class AiService:
    """Orchestrates local Ollama inference with automatic deterministic fallbacks & history."""

    def __init__(self, session: Session, *, ollama_client: OllamaClient | None = None) -> None:
        self._session = session
        self._client = ollama_client or OllamaClient()

    def _record_history(
        self,
        *,
        company: Company | None,
        interaction_type: str,
        prompt_summary: str,
        response_text: str,
        source_context: dict[str, Any],
        engine_used: str,
        model_name: str | None,
        is_fallback: bool,
        tone: str | None = None,
        duration_ms: int | None = None,
        structured_json: dict[str, Any] | None = None,
    ) -> AiInteraction:
        entry = AiInteraction(
            company_id=company.id if company else None,
            interaction_type=interaction_type,
            prompt_summary=prompt_summary[:600],
            response_text=response_text[: get_settings().ollama_max_response_chars],
            structured_json=structured_json,
            source_context_json=source_context,
            engine_used=engine_used,
            model_name=model_name,
            is_fallback=is_fallback,
            tone=tone,
            duration_ms=duration_ms,
            is_mock=company.is_mock if company else False,
        )
        self._session.add(entry)
        self._session.commit()
        return entry

    async def analyze_company(
        self,
        company: Company,
        *,
        model: str | None = None,
        use_ollama: bool = True,
    ) -> dict[str, Any]:
        ctx = build_company_context(self._session, company)
        warning: str | None = None
        engine_used = "deterministic_fallback"
        model_name: str | None = None
        is_fallback = True
        duration_ms: int | None = None
        text: str

        if use_ollama:
            prompt = build_company_analysis_prompt(ctx)
            try:
                res = await self._client.generate(prompt, system=STRICT_GROUNDING_SYSTEM, model=model)
                text = res.text
                engine_used = "ollama"
                model_name = res.model
                duration_ms = res.duration_ms
                is_fallback = False
            except OllamaError as exc:
                warning = f"Ollama unavailable ({exc}) — returned deterministic rule-based analysis instead."
                text = fallback_company_analysis(ctx)
        else:
            text = fallback_company_analysis(ctx)

        saved = self._record_history(
            company=company,
            interaction_type="company_analysis",
            prompt_summary=f"Company analysis for {company.legal_name}",
            response_text=text,
            source_context={"source_urls": ctx["source_urls"], "is_mock": ctx["is_mock"]},
            engine_used=engine_used,
            model_name=model_name,
            is_fallback=is_fallback,
            duration_ms=duration_ms,
        )
        return {
            "interaction_id": saved.id,
            "company_id": company.id,
            "company_name": company.legal_name,
            "response_text": text,
            "engine_used": engine_used,
            "model_name": model_name,
            "is_fallback": is_fallback,
            "warning": warning,
            "verified_facts": ctx,
            "created_at": saved.created_at,
            "label": "AI Suggestions — review verified sources before taking action.",
        }

    async def explain_opportunity(
        self,
        company: Company,
        *,
        model: str | None = None,
        use_ollama: bool = True,
    ) -> dict[str, Any]:
        ctx = build_company_context(self._session, company)
        warning: str | None = None
        engine_used = "deterministic_fallback"
        model_name: str | None = None
        is_fallback = True
        duration_ms: int | None = None

        if use_ollama:
            prompt = build_opportunity_explanation_prompt(ctx)
            try:
                res = await self._client.generate(prompt, system=STRICT_GROUNDING_SYSTEM, model=model)
                text = res.text
                engine_used = "ollama"
                model_name = res.model
                duration_ms = res.duration_ms
                is_fallback = False
            except OllamaError as exc:
                warning = f"Ollama unavailable ({exc}) — returned deterministic explanation instead."
                text = fallback_opportunity_explanation(ctx)
        else:
            text = fallback_opportunity_explanation(ctx)

        saved = self._record_history(
            company=company,
            interaction_type="opportunity_explanation",
            prompt_summary=f"Opportunity Radar explanation for {company.legal_name}",
            response_text=text,
            source_context={"radar_score": ctx["radar_score"], "source_urls": ctx["source_urls"]},
            engine_used=engine_used,
            model_name=model_name,
            is_fallback=is_fallback,
            duration_ms=duration_ms,
        )
        return {
            "interaction_id": saved.id,
            "company_id": company.id,
            "company_name": company.legal_name,
            "radar_score": ctx["radar_score"],
            "radar_tier": ctx["radar_tier"],
            "response_text": text,
            "engine_used": engine_used,
            "model_name": model_name,
            "is_fallback": is_fallback,
            "warning": warning,
            "verified_facts": ctx,
            "created_at": saved.created_at,
            "label": "Score authority: Phase 3 deterministic engine (AI cannot alter scores).",
        }

    async def generate_outreach(
        self,
        company: Company,
        *,
        template_key: str,
        tone: str = "formal",
        custom_note: str | None = None,
        model: str | None = None,
        use_ollama: bool = True,
        save_to_lead_id: str | None = None,
    ) -> dict[str, Any]:
        ctx = build_company_context(self._session, company)
        warning_list: list[str] = []
        engine_used = "deterministic_fallback"
        model_name: str | None = None
        is_fallback = True
        duration_ms: int | None = None

        fb_subject, fb_body, fb_facts, fb_warnings = fallback_outreach_draft(
            template_key=template_key,
            tone=tone,
            ctx=ctx,
            custom_note=custom_note,
        )

        subject, body, facts_meta = fb_subject, fb_body, fb_facts
        if use_ollama:
            prompt = build_outreach_draft_prompt(
                template_key=template_key,
                tone=tone,
                context=ctx,
                custom_note=custom_note,
            )
            try:
                res = await self._client.generate(prompt, system=STRICT_GROUNDING_SYSTEM, model=model)
                subject, body = parse_email_draft_output(res.text, fb_subject)
                engine_used = "ollama"
                model_name = res.model
                duration_ms = res.duration_ms
                is_fallback = False
                facts_meta = {
                    "mode": "evidence_grounded" if (ctx["website_observations"] or ctx["public_requirements"]) else "general",
                    "facts_used": fb_facts.get("facts_used", []),
                    "source_urls": ctx["source_urls"],
                    "provider": f"ollama:{res.model}",
                    "tone": tone,
                }
            except OllamaError as exc:
                warning_list.append(f"Ollama unavailable ({exc}) — fell back to deterministic template generator.")
                warning_list.extend(fb_warnings)
        else:
            warning_list.extend(fb_warnings)

        saved_draft_id: str | None = None
        if save_to_lead_id:
            crm_repo = CrmRepository(self._session)
            lead = crm_repo.get_lead(save_to_lead_id)
            if lead is not None:
                draft = crm_repo.save_draft(
                    lead,
                    template_key=template_key,
                    recipient_address=lead.business_email,
                    subject=subject,
                    body=body,
                    generator_type=("ollama" if engine_used == "ollama" else "template"),
                    personalization_facts=facts_meta,
                )
                saved_draft_id = draft.id

        saved = self._record_history(
            company=company,
            interaction_type="outreach_draft",
            prompt_summary=f"Outreach draft ({template_key}, {tone}) for {company.legal_name}",
            response_text=f"Subject: {subject}\n\n{body}",
            source_context={"source_urls": ctx["source_urls"], "template_key": template_key},
            engine_used=engine_used,
            model_name=model_name,
            is_fallback=is_fallback,
            tone=tone,
            duration_ms=duration_ms,
            structured_json={"subject": subject, "body": body, "template_key": template_key},
        )
        return {
            "interaction_id": saved.id,
            "company_id": company.id,
            "company_name": company.legal_name,
            "template_key": template_key,
            "tone": tone,
            "subject": subject,
            "body": body,
            "engine_used": engine_used,
            "model_name": model_name,
            "is_fallback": is_fallback,
            "warnings": warning_list,
            "personalization_facts": facts_meta,
            "saved_draft_id": saved_draft_id,
            "created_at": saved.created_at,
        }

    async def ask_assistant(
        self,
        question: str,
        *,
        company: Company | None = None,
        data_type: str = "all",
        model: str | None = None,
        use_ollama: bool = True,
    ) -> dict[str, Any]:
        snapshot = build_assistant_snapshot(
            self._session,
            company_id=company.id if company else None,
            data_type=data_type,
        )
        warning: str | None = None
        engine_used = "deterministic_fallback"
        model_name: str | None = None
        is_fallback = True
        duration_ms: int | None = None

        if use_ollama:
            prompt = build_assistant_chat_prompt(question, snapshot)
            try:
                res = await self._client.generate(prompt, system=STRICT_GROUNDING_SYSTEM, model=model)
                text = res.text
                engine_used = "ollama"
                model_name = res.model
                duration_ms = res.duration_ms
                is_fallback = False
            except OllamaError as exc:
                warning = f"Ollama unavailable ({exc}) — answered from database using deterministic summary."
                text = fallback_assistant_answer(question, snapshot)
        else:
            text = fallback_assistant_answer(question, snapshot)

        saved = self._record_history(
            company=company,
            interaction_type="assistant_chat",
            prompt_summary=question.strip(),
            response_text=text,
            source_context={
                "data_type": data_type,
                "total_companies": snapshot["total_companies"],
                "selected_company_id": company.id if company else None,
            },
            engine_used=engine_used,
            model_name=model_name,
            is_fallback=is_fallback,
            duration_ms=duration_ms,
        )
        return {
            "interaction_id": saved.id,
            "question": question.strip(),
            "company_id": company.id if company else None,
            "response_text": text,
            "engine_used": engine_used,
            "model_name": model_name,
            "is_fallback": is_fallback,
            "warning": warning,
            "created_at": saved.created_at,
        }
