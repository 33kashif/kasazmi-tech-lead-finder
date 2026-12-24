"""Outreach draft generator provider interface prepared for optional local Ollama AI (Phase 9).

Zero-budget guarantee:
- The application works 100% using the deterministic `TemplateOutreachProvider`.
- No API key or paid AI subscription is required or accepted.
- Phase 9 will plug in a live local Ollama implementation behind `OutreachDraftProvider`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class DraftContext:
    """Verified facts supplied to any outreach draft generator (never invent missing facts)."""

    company_name: str
    industry: str | None = None
    city: str | None = None
    country: str | None = None
    website_url: str | None = None
    website_observations: list[str] = field(default_factory=list)
    public_requirements: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    sender_name: str = "KASAZMI TECH"
    sender_signature: str = "KASAZMI TECH · Web & Software Solutions"
    custom_note: str | None = None


@dataclass(frozen=True)
class GeneratedDraft:
    """Result returned by any draft generator provider."""

    template_key: str
    generator_type: str  # 'template' | 'ollama' | 'manual'
    subject: str
    body: str
    personalization_mode: str  # 'evidence_grounded' | 'general'
    personalization_facts: dict[str, Any]
    warnings: list[str] = field(default_factory=list)


class OutreachDraftProvider(Protocol):
    """Protocol implemented by the deterministic template engine (Phase 8) and Ollama (Phase 9)."""

    provider_name: str

    def generate(self, template_key: str, context: DraftContext) -> GeneratedDraft:
        ...


class OllamaDraftProviderStub:
    """Placeholder interface for Phase 9 optional local Ollama model integration."""

    provider_name = "ollama-stub"

    def is_available(self) -> bool:
        return False

    def generate(self, template_key: str, context: DraftContext) -> GeneratedDraft:
        raise NotImplementedError(
            "Local Ollama AI drafting will be enabled in Phase 9. Using deterministic template generator instead."
        )
