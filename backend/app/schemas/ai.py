"""Pydantic schemas for Phase 9 optional local Ollama AI endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AiTone = Literal["formal", "friendly", "persuasive"]

OutreachTemplateKey = Literal[
    "website_development",
    "website_redesign",
    "website_maintenance",
    "business_proposal",
    "ecommerce_development",
    "custom_software",
    "follow_up",
    "proposal_follow_up",
]

AiInteractionType = Literal[
    "company_analysis",
    "opportunity_explanation",
    "outreach_draft",
    "assistant_chat",
]


class InstalledModelResponse(BaseModel):
    name: str
    size_gb: float | None = None
    modified_at: str | None = None


class OllamaStatusResponse(BaseModel):
    ollama_running: bool
    configured_enabled: bool
    base_url: str
    default_model: str
    selected_model: str
    model_available: bool
    available_models: list[InstalledModelResponse]
    error_message: str | None = None
    setup_hint: str


class AiCompanyRequest(BaseModel):
    company_id: str
    model: str | None = Field(default=None, max_length=120)
    use_ollama: bool = True


class AiOutreachRequest(BaseModel):
    company_id: str
    template_key: OutreachTemplateKey = "website_development"
    tone: AiTone = "formal"
    custom_note: str | None = Field(default=None, max_length=1500)
    model: str | None = Field(default=None, max_length=120)
    use_ollama: bool = True
    save_to_lead_id: str | None = None


class AiAssistantRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    company_id: str | None = None
    data_type: Literal["all", "real", "mock"] = "all"
    model: str | None = Field(default=None, max_length=120)
    use_ollama: bool = True


class AiInsightResponse(BaseModel):
    interaction_id: str
    company_id: str
    company_name: str
    radar_score: int | None = None
    radar_tier: str | None = None
    response_text: str
    engine_used: str
    model_name: str | None = None
    is_fallback: bool
    warning: str | None = None
    verified_facts: dict[str, Any]
    created_at: datetime
    label: str


class AiOutreachResponse(BaseModel):
    interaction_id: str
    company_id: str
    company_name: str
    template_key: str
    tone: AiTone
    subject: str
    body: str
    engine_used: str
    model_name: str | None = None
    is_fallback: bool
    warnings: list[str]
    personalization_facts: dict[str, Any]
    saved_draft_id: str | None = None
    created_at: datetime


class AiAssistantResponse(BaseModel):
    interaction_id: str
    question: str
    company_id: str | None = None
    response_text: str
    engine_used: str
    model_name: str | None = None
    is_fallback: bool
    warning: str | None = None
    created_at: datetime


class AiHistoryItem(BaseModel):
    id: str
    company_id: str | None = None
    interaction_type: AiInteractionType
    prompt_summary: str
    response_text: str
    engine_used: str
    model_name: str | None = None
    is_fallback: bool
    tone: str | None = None
    duration_ms: int | None = None
    is_mock: bool
    created_at: datetime
