"""Deterministic, zero-dependency fallback builders when Ollama is unavailable (Phase 9).

Guarantees every Phase 9 button and chat prompt works smoothly with zero models installed.
"""

from __future__ import annotations

from typing import Any

from app.services.outreach.provider import DraftContext
from app.services.outreach.templates import TemplateOutreachProvider


def _format_bullets(items: list[str], empty_text: str) -> str:
    if not items:
        return f"- {empty_text}"
    return "\n".join(f"- {item}" for item in items)


def fallback_company_analysis(ctx: dict[str, Any]) -> str:
    name = ctx.get("company_name", "This company")
    industry = ctx.get("industry") or "Industry not recorded"
    loc = ", ".join(p for p in (ctx.get("city"), ctx.get("country")) if p) or "Location not recorded"
    website = ctx.get("website_url") or "Website not found in available sources"
    observations: list[str] = list(ctx.get("website_observations") or [])
    signals: list[str] = list(ctx.get("opportunity_signals") or [])
    score = ctx.get("radar_score")
    tier = ctx.get("radar_tier")
    services: list[str] = list(ctx.get("suggested_services") or ["Discovery call & website presence review"])

    verified_lines = [
        f"Company: {name}" + (" [MOCK DATA]" if ctx.get("is_mock") else " [REAL RECORD]"),
        f"Industry: {industry}",
        f"Location: {loc}",
        f"Website: {website}",
        f"Opportunity Radar Score: {score}/100 ({str(tier).upper()})" if score is not None else "Opportunity Radar Score: Not calculated yet",
    ]
    sources: list[str] = list(ctx.get("source_urls") or [])
    if sources:
        verified_lines.append(f"Sources on file: {', '.join(sources[:3])}")

    next_action = (
        "Run a website audit or review existing findings, then verify a public business contact before drafting outreach."
        if ctx.get("website_url")
        else "Verify whether the business has an official website outside OSM before proposing website development."
    )

    return (
        "*(Generated via deterministic fallback — Ollama offline or disabled)*\n\n"
        "## Verified Facts Used\n"
        f"{_format_bullets(verified_lines, 'No verified details available.')}\n\n"
        "## Company Overview (Suggestion)\n"
        f"- {name} is listed under **{industry}** in **{loc}**.\n"
        "- No unverified revenue, team size, or traffic estimates are assumed.\n\n"
        "## Industry Summary (Suggestion)\n"
        f"- Businesses in **{industry}** typically benefit from clear service pages, mobile usability, local SEO, and fast inquiry forms.\n\n"
        "## Website Observations\n"
        f"{_format_bullets(observations, 'No completed website audit issues stored yet.')}\n\n"
        "## Possible Digital Service Requirements (Suggestion)\n"
        f"{_format_bullets(signals, 'No active public hiring or digital project signals stored yet.')}\n\n"
        "## Potential Website Development Opportunities (Suggestion)\n"
        f"- Priority tier is **{str(tier).upper() if tier else 'UNSCORED'}** based on stored evidence.\n\n"
        "## Suggested KASAZMI TECH Services\n"
        f"{_format_bullets(services, 'General website consultation')}\n\n"
        "## Recommended Next Action\n"
        f"- {next_action}"
    )


def fallback_opportunity_explanation(ctx: dict[str, Any]) -> str:
    name = ctx.get("company_name", "This company")
    score = ctx.get("radar_score")
    tier = str(ctx.get("radar_tier") or "unscored").upper()
    signals: list[str] = list(ctx.get("opportunity_signals") or [])
    observations: list[str] = list(ctx.get("website_observations") or [])
    services: list[str] = list(ctx.get("suggested_services") or ["Introductory digital review"])

    score_line = (
        f"Phase 3 deterministic score is **{score}/100 ({tier})**. Local AI never modifies this score."
        if score is not None
        else "No Phase 3 Radar score has been calculated yet."
    )
    return (
        "*(Generated via deterministic fallback — Ollama offline or disabled)*\n\n"
        "## Why This Business May Be a Lead\n"
        f"- {score_line}\n"
        f"- Summary: {ctx.get('radar_summary') or 'Review signals and verify sources before reaching out.'}\n\n"
        "## Signal Summary (Verified Facts)\n"
        f"{_format_bullets(signals, 'No verified scoring signals stored yet.')}\n\n"
        "## Website Audit Findings Explained Simply\n"
        f"{_format_bullets(observations, 'No completed website audit findings stored yet.')}\n\n"
        "## Suggested Digital Services (Suggestion)\n"
        f"{_format_bullets(services, 'General web consultation')}\n\n"
        "## Quick Research Summary & Next Step\n"
        f"- Confirm {name}'s public contact details in Contact Intel, import to CRM, and prepare a human-reviewed draft."
    )


def fallback_outreach_draft(
    *,
    template_key: str,
    tone: str,
    ctx: dict[str, Any],
    custom_note: str | None = None,
) -> tuple[str, str, dict[str, Any], list[str]]:
    provider = TemplateOutreachProvider()
    draft_ctx = DraftContext(
        company_name=str(ctx.get("company_name") or "your company"),
        industry=ctx.get("industry"),
        city=ctx.get("city"),
        country=ctx.get("country"),
        website_url=ctx.get("website_url"),
        website_observations=list(ctx.get("website_observations") or []),
        public_requirements=list(ctx.get("public_requirements") or []),
        source_urls=list(ctx.get("source_urls") or []),
        custom_note=custom_note,
    )
    gen = provider.generate(template_key, draft_ctx)
    body = gen.body
    if tone == "friendly":
        body = body.replace("Hello ", "Hi ").replace("Best regards,", "Warm regards,")
    elif tone == "persuasive":
        body = body.replace(
            "Best regards,",
            "If improving conversions and inquiry clarity is a focus this quarter, happy to share a concise roadmap.\n\nBest regards,",
        )
    warnings = list(gen.warnings)
    warnings.append("Generated with deterministic template fallback (Ollama unavailable or disabled).")
    return gen.subject, body, gen.personalization_facts, warnings


def fallback_assistant_answer(question: str, snapshot: dict[str, Any]) -> str:
    q = question.lower()
    company = snapshot.get("selected_company")
    top_leads: list[dict[str, Any]] = list(snapshot.get("top_radar_companies") or [])
    recent_opps: list[dict[str, Any]] = list(snapshot.get("recent_opportunities") or [])

    if company and any(k in q for k in ("why", "offer", "service", "website", "improve", "email", "first")):
        if "email" in q or "first" in q:
            subj, body, _, _ = fallback_outreach_draft(
                template_key="website_development",
                tone="formal",
                ctx=company,
            )
            return (
                "*(Deterministic fallback answer — Ollama offline or disabled)*\n\n"
                f"**Suggested First Email for {company['company_name']}**\n"
                f"- **Subject:** {subj}\n\n{body}"
            )
        return fallback_opportunity_explanation(company)

    if any(k in q for k in ("prioritize", "top", "best", "hot", "lead")):
        lines = [
            f"- **{item['company_name']}** ({item['score']}/100, {item['tier'].upper()}) — {item['location']}"
            + (" [MOCK]" if item.get("is_mock") else "")
            for item in top_leads[:5]
        ]
        return (
            "*(Deterministic fallback answer — Ollama offline or disabled)*\n\n"
            "## Priority Leads from Opportunity Radar\n"
            f"{_format_bullets(lines, 'No scored companies found in the database yet.')}\n\n"
            "*Suggestion: Verify contact details and source links before reaching out.*"
        )

    if any(k in q for k in ("today", "discover", "opportunit", "summar")):
        lines = [
            f"- **{o['company_name']}**: {o['title']} ({o['opportunity_type'].replace('_', ' ')})"
            for o in recent_opps[:5]
        ]
        return (
            "*(Deterministic fallback answer — Ollama offline or disabled)*\n\n"
            "## Recent Discovered Opportunities Summary\n"
            f"{_format_bullets(lines, 'No public opportunity postings stored yet. Run a scan in Public Opportunities.')}\n\n"
            f"Database totals: {snapshot.get('total_companies', 0)} companies, "
            f"{snapshot.get('total_crm_leads', 0)} CRM leads, "
            f"{snapshot.get('total_audits', 0)} website audits."
        )

    return (
        "*(Deterministic fallback answer — Ollama offline or disabled)*\n\n"
        f"Current database contains **{snapshot.get('total_companies', 0)}** companies "
        f"(**{snapshot.get('real_companies', 0)}** REAL, **{snapshot.get('mock_companies', 0)}** MOCK), "
        f"**{snapshot.get('total_audits', 0)}** website audits, "
        f"**{snapshot.get('total_opportunities', 0)}** public opportunities, and "
        f"**{snapshot.get('total_crm_leads', 0)}** CRM leads.\n\n"
        "Ask about prioritizing leads, summarizing discovered opportunities, or select a specific company for tailored analysis."
    )
