"""Fact-grounded prompt builders for Phase 9 Local Ollama AI.

Strict rules baked into every system prompt:
- Never invent company facts, revenue, traffic, staff counts, or job posts.
- Always distinguish VERIFIED FACTS from AI SUGGESTIONS / ASSUMPTIONS.
- Never claim to modify Opportunity Radar scores (Phase 3 deterministic math is authoritative).
- Never emit shell commands or auto-send emails.
"""

from __future__ import annotations

import json
from typing import Any

STRICT_GROUNDING_SYSTEM = (
    "You are a careful, concise B2B research assistant for KASAZMI TECH (a web & software development agency). "
    "RULES: Use ONLY the verified facts provided in the user prompt. NEVER invent company details, traffic, "
    "revenue, employees, emails, or job openings. Clearly separate 'Verified Facts' from 'AI Suggestions'. "
    "If data is missing, state explicitly that it is missing. Do NOT output executable commands or SQL. "
    "Keep responses clear, structured, and beginner-friendly."
)


def build_company_analysis_prompt(context: dict[str, Any]) -> str:
    return (
        "Analyze the following business record using ONLY these verified facts.\n"
        "Respond with these exact markdown headings:\n"
        "## Verified Facts Used\n"
        "## Company Overview (AI Suggestion)\n"
        "## Industry Summary (AI Suggestion)\n"
        "## Website Observations\n"
        "## Possible Digital Service Requirements (AI Suggestion)\n"
        "## Potential Website Development Opportunities (AI Suggestion)\n"
        "## Suggested KASAZMI TECH Services\n"
        "## Recommended Next Action\n\n"
        f"DATABASE FACTS:\n{json.dumps(context, indent=2, default=str)}"
    )


def build_opportunity_explanation_prompt(context: dict[str, Any]) -> str:
    return (
        "Explain this company's Opportunity Radar score in simple, beginner-friendly language.\n"
        "NOTE: The numeric score was calculated by the deterministic Phase 3 engine. "
        "Do NOT recalculate or alter the score.\n"
        "Respond with these headings:\n"
        "## Why This Business May Be a Lead\n"
        "## Signal Summary (Verified Facts)\n"
        "## Website Audit Findings Explained Simply\n"
        "## Suggested Digital Services (AI Suggestion)\n"
        "## Quick Research Summary & Next Step\n\n"
        f"OPPORTUNITY DATA:\n{json.dumps(context, indent=2, default=str)}"
    )


def build_outreach_draft_prompt(
    *,
    template_key: str,
    tone: str,
    context: dict[str, Any],
    custom_note: str | None = None,
) -> str:
    tone_instruction = {
        "formal": "Tone: formal, executive, respectful, concise.",
        "friendly": "Tone: warm, approachable, conversational yet professional.",
        "persuasive": "Tone: value-focused and compelling without hype, fake urgency, or fabricated stats.",
    }.get(tone, "Tone: formal, professional, concise.")

    extra = f"\nOptional user context: {custom_note.strip()}" if custom_note and custom_note.strip() else ""
    return (
        f"Write a short personalized B2B outreach email draft for template '{template_key}'.\n"
        f"{tone_instruction}\n"
        "Use ONLY verified facts below. Never invent audit issues, metrics, or vacancies.\n"
        "Format strictly as:\n"
        "Subject: <one concise subject line>\n\n"
        "<email body signed off as KASAZMI TECH>\n"
        f"{extra}\n\n"
        f"VERIFIED FACTS:\n{json.dumps(context, indent=2, default=str)}"
    )


def build_assistant_chat_prompt(question: str, db_snapshot: dict[str, Any]) -> str:
    return (
        "Answer the user's question using ONLY the database records below.\n"
        "If the requested information is missing from the database, say clearly what is missing instead of guessing.\n"
        "Label recommendations as suggestions.\n\n"
        f"USER QUESTION: {question.strip()}\n\n"
        f"DATABASE SNAPSHOT:\n{json.dumps(db_snapshot, indent=2, default=str)}"
    )


def parse_email_draft_output(raw_text: str, fallback_subject: str) -> tuple[str, str]:
    """Extract `Subject:` line and clean email body from free-form model output."""
    lines = raw_text.strip().splitlines()
    subject = fallback_subject
    body_lines = lines
    for idx, line in enumerate(lines[:5]):
        stripped = line.strip()
        if stripped.lower().startswith("subject:"):
            candidate = stripped.split(":", maxsplit=1)[1].strip()
            if candidate:
                subject = candidate[:255]
            body_lines = lines[idx + 1 :]
            break
    body = "\n".join(body_lines).strip()
    return subject, body or raw_text.strip()
