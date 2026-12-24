"""Zero-cost, evidence-grounded template outreach email generator (Phase 8).

Strict honesty rules:
- Uses ONLY company fields and verified website/public-opportunity facts supplied in `DraftContext`.
- NEVER fabricates rankings, traffic numbers, job vacancies, revenue, or company problems.
- When no reliable personalization evidence exists, explicitly emits a clean, general
  professional message and sets `personalization_mode="general"`.
- Never sends emails automatically.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.services.outreach.provider import DraftContext, GeneratedDraft


@dataclass(frozen=True)
class OutreachTemplateMeta:
    key: str
    label: str
    description: str
    recommended_for: str


TEMPLATE_CATALOG: tuple[OutreachTemplateMeta, ...] = (
    OutreachTemplateMeta(
        key="website_development",
        label="Website Development",
        description="Introduce modern, mobile-ready business website development services.",
        recommended_for="Businesses without an official website found or launching new ventures.",
    ),
    OutreachTemplateMeta(
        key="website_redesign",
        label="Website Redesign",
        description="Offer a redesign grounded in verified website audit findings.",
        recommended_for="Companies with outdated design, poor mobile usability, or weak SEO metadata.",
    ),
    OutreachTemplateMeta(
        key="website_maintenance",
        label="Website Maintenance",
        description="Propose ongoing security, SSL, uptime, and technical support.",
        recommended_for="Companies showing broken links, missing HTTPS/headers, or routine care needs.",
    ),
    OutreachTemplateMeta(
        key="business_proposal",
        label="Business Website Proposal",
        description="Structured high-level proposal intro tailored to company industry & location.",
        recommended_for="Qualified leads ready for a scoped discovery call.",
    ),
    OutreachTemplateMeta(
        key="ecommerce_development",
        label="E-commerce Development",
        description="Online store, catalog, and checkout development proposal.",
        recommended_for="Companies expanding online sales or requesting e-commerce capabilities.",
    ),
    OutreachTemplateMeta(
        key="custom_software",
        label="Custom Software Development",
        description="Tailored web apps, internal dashboards, and automation engineering.",
        recommended_for="Companies publicly hiring developers or seeking software solutions.",
    ),
    OutreachTemplateMeta(
        key="follow_up",
        label="Follow-up Email",
        description="Polite, concise check-in following an earlier manual introduction.",
        recommended_for="Contacted leads awaiting a reply.",
    ),
    OutreachTemplateMeta(
        key="proposal_follow_up",
        label="Proposal Follow-up",
        description="Check in after sending a website or software project proposal.",
        recommended_for="Leads in Proposal Sent or Negotiation stages.",
    ),
)

VALID_TEMPLATE_KEYS: frozenset[str] = frozenset(t.key for t in TEMPLATE_CATALOG)


def _format_location(city: str | None, country: str | None) -> str | None:
    parts = [p.strip() for p in (city, country) if p and p.strip()]
    return ", ".join(parts) if parts else None


def _evidence_bullets(items: list[str], *, limit: int = 3) -> list[str]:
    clean = [i.strip() for i in items if i and i.strip()]
    return clean[:limit]


class TemplateOutreachProvider:
    """Deterministic zero-budget email draft generator using verified company evidence."""

    provider_name = "deterministic-template"

    def generate(self, template_key: str, context: DraftContext) -> GeneratedDraft:
        if template_key not in VALID_TEMPLATE_KEYS:
            raise ValueError(f"Unsupported outreach template key: {template_key}")

        company = context.company_name.strip()
        location = _format_location(context.city, context.country)
        industry = context.industry.strip() if context.industry and context.industry.strip() else None
        obs = _evidence_bullets(context.website_observations)
        reqs = _evidence_bullets(context.public_requirements)
        has_verified_evidence = bool(obs or reqs)

        facts_used: list[str] = [f"Company name: {company}"]
        if industry:
            facts_used.append(f"Industry: {industry}")
        if location:
            facts_used.append(f"Location: {location}")
        if context.website_url:
            facts_used.append(f"Website on file: {context.website_url}")
        for o in obs:
            facts_used.append(f"Verified website observation: {o}")
        for r in reqs:
            facts_used.append(f"Public requirement/signal: {r}")

        warnings: list[str] = []
        if not has_verified_evidence:
            warnings.append(
                "No verified website audit or public hiring evidence on file — generated a general professional draft without inventing specifics."
            )

        context_phrase = ""
        if industry and location:
            context_phrase = f" in the {industry} sector in {location}"
        elif industry:
            context_phrase = f" in the {industry} sector"
        elif location:
            context_phrase = f" in {location}"

        obs_block = ""
        if obs:
            lines = "\n".join(f"- {item}" for item in obs)
            obs_block = f"\nDuring a review of your publicly accessible website, we noted:\n{lines}\n"

        req_block = ""
        if reqs:
            lines = "\n".join(f"- {item}" for item in reqs)
            req_block = f"\nWe noticed publicly listed information suggesting relevant technical needs:\n{lines}\n"

        extra_note = f"\n{context.custom_note.strip()}\n" if context.custom_note and context.custom_note.strip() else ""
        sig = f"\nBest regards,\n{context.sender_name}\n{context.sender_signature}"

        if template_key == "website_development":
            subject = f"Website development support for {company}"
            opening = (
                f"I hope you are doing well. We are reaching out from {context.sender_name} regarding "
                f"digital presence and business website development for {company}{context_phrase}."
            )
            middle = req_block if reqs else (
                "\nA fast, mobile-friendly website makes it easier for prospective clients to discover your services, "
                "verify credibility, and submit inquiries directly.\n"
            )
            cta = (
                "\nIf building or upgrading your official website is on your roadmap, I would be happy to share "
                "a concise scope outline and timeline tailored to your goals.\n"
            )
            body = f"Hello {company} Team,\n\n{opening}\n{middle}{extra_note}{cta}{sig}"

        elif template_key == "website_redesign":
            subject = f"Practical website redesign ideas for {company}"
            opening = (
                f"I hope this message finds you well. At {context.sender_name}, we help businesses{context_phrase} "
                f"modernize their websites for clarity, mobile usability, and search visibility."
            )
            middle = obs_block if obs else (
                "\nIf you are planning to refresh your current site's design, mobile experience, or lead-capture flow, "
                "we can prepare a practical, no-obligation redesign plan.\n"
            )
            cta = (
                "\nWould you be open to a brief 15-minute call or receiving a short summary of suggested improvements?\n"
            )
            body = f"Hello {company} Team,\n\n{opening}\n{middle}{extra_note}{cta}{sig}"

        elif template_key == "website_maintenance":
            subject = f"Ongoing website maintenance & technical care for {company}"
            opening = (
                f"I hope you are having a productive week. {context.sender_name} supports companies{context_phrase} "
                f"with dependable website maintenance, updates, HTTPS/security hygiene, and performance checks."
            )
            middle = obs_block if obs else (
                "\nProactive monthly care helps prevent broken pages, expired certificates, slow loading speeds, "
                "and unplanned downtime.\n"
            )
            cta = (
                "\nIf you would like a simple checklist or flexible monthly support option for your team, "
                "please let me know and I will gladly share details.\n"
            )
            body = f"Hello {company} Team,\n\n{opening}\n{middle}{extra_note}{cta}{sig}"

        elif template_key == "business_proposal":
            subject = f"Business website proposal overview — {company}"
            opening = (
                f"Thank you for your time. Below is a concise overview of how {context.sender_name} can support "
                f"{company}{context_phrase} with a modern, reliable web platform."
            )
            evidence_sec = f"{obs_block}{req_block}" if (obs or reqs) else ""
            scope = (
                "\nTypical deliverables include:\n"
                "- Clear service pages & mobile-responsive design\n"
                "- Technical SEO fundamentals, HTTPS & speed hygiene\n"
                "- Contact/inquiry workflows tailored to your sales process\n"
                "- Transparent milestone timeline & post-launch handover\n"
            )
            cta = "\nPlease let me know if you would like to review a full scope estimate or schedule a short walkthrough.\n"
            body = f"Hello {company} Team,\n\n{opening}\n{evidence_sec}{scope}{extra_note}{cta}{sig}"

        elif template_key == "ecommerce_development":
            subject = f"E-commerce development support for {company}"
            opening = (
                f"I hope you are well. {context.sender_name} partners with growing businesses{context_phrase} "
                f"to build fast, trustworthy e-commerce storefronts and product catalogs."
            )
            middle = req_block if reqs else (
                "\nWhether launching a new online store or improving catalog navigation and checkout speed, "
                "our focus is reliable performance on both mobile and desktop.\n"
            )
            cta = "\nIf an online store or storefront upgrade is planned this quarter, I would be glad to share an approach and estimate.\n"
            body = f"Hello {company} Team,\n\n{opening}\n{middle}{extra_note}{cta}{sig}"

        elif template_key == "custom_software":
            subject = f"Web application & software development for {company}"
            opening = (
                f"I hope you are doing well. {context.sender_name} helps organizations{context_phrase} "
                f"design and deliver custom web applications, internal dashboards, and workflow software."
            )
            middle = req_block if reqs else (
                "\nIf your team needs extra engineering capacity for customer portals, APIs, or internal tools, "
                "we can support you on a scoped project basis.\n"
            )
            cta = "\nWould a brief introductory discussion be helpful to explore whether our team could assist?\n"
            body = f"Hello {company} Team,\n\n{opening}\n{middle}{extra_note}{cta}{sig}"

        elif template_key == "follow_up":
            subject = f"Following up — {company}"
            body = (
                f"Hello {company} Team,\n\n"
                f"I wanted to briefly follow up on my previous note regarding how {context.sender_name} "
                f"could support {company}{context_phrase} with web or software services.\n"
                f"{obs_block}{req_block}{extra_note}\n"
                f"No rush at all — if this is not a priority right now, simply let me know and I will close the loop.\n"
                f"{sig}"
            )

        else:  # proposal_follow_up
            subject = f"Checking in on our proposal for {company}"
            body = (
                f"Hello {company} Team,\n\n"
                f"I am checking in regarding the proposal we shared for {company}{context_phrase}. "
                f"Please let me know if any scope details, deliverables, or timeline adjustments would be helpful.\n"
                f"{extra_note}\n"
                f"I am happy to jump on a quick call whenever convenient for your team.\n"
                f"{sig}"
            )

        personalization_meta: dict[str, Any] = {
            "mode": "evidence_grounded" if has_verified_evidence else "general",
            "facts_used": facts_used,
            "source_urls": context.source_urls[:8],
            "provider": self.provider_name,
        }

        return GeneratedDraft(
            template_key=template_key,
            generator_type="template",
            subject=subject[:255],
            body=body.strip() + "\n",
            personalization_mode="evidence_grounded" if has_verified_evidence else "general",
            personalization_facts=personalization_meta,
            warnings=warnings,
        )
