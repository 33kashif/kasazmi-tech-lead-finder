"""Pydantic schemas for Phase 8 CRM & Smart Outreach Management."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

CrmStage = Literal[
    "new",
    "researching",
    "qualified",
    "contacted",
    "follow_up_required",
    "interested",
    "proposal_sent",
    "negotiation",
    "converted",
    "lost",
]

LeadPriority = Literal["high", "medium", "low"]

LeadSource = Literal[
    "manual",
    "radar",
    "osm_discovery",
    "public_opportunity",
    "contact_intel",
]

FollowUpStatus = Literal["pending", "completed", "cancelled"]

DraftTemplateKey = Literal[
    "website_development",
    "website_redesign",
    "website_maintenance",
    "business_proposal",
    "ecommerce_development",
    "custom_software",
    "follow_up",
    "proposal_follow_up",
]

ApprovalStatus = Literal["draft", "approved", "rejected", "suppressed"]

LeadSortBy = Literal[
    "updated_desc",
    "created_desc",
    "score_desc",
    "follow_up_asc",
    "company_name",
]


class LeadCreateRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=255)
    industry: str | None = Field(default=None, max_length=120)
    website_url: str | None = Field(default=None, max_length=1000)
    country: str = Field(default="UAE", max_length=100)
    city: str = Field(default="Dubai", max_length=120)
    business_email: str | None = Field(default=None, max_length=320)
    business_phone: str | None = Field(default=None, max_length=60)
    contact_source: str | None = Field(default=None, max_length=1000)
    lead_source: LeadSource = "manual"
    opportunity_score: int | None = Field(default=None, ge=0, le=100)
    opportunity_evidence: str | None = Field(default=None, max_length=4000)
    status: CrmStage = "new"
    priority: LeadPriority = "medium"
    tags: list[str] = Field(default_factory=list, max_length=20)
    notes: str | None = Field(default=None, max_length=4000)
    next_follow_up_at: datetime | None = None
    is_mock: bool = False


class ImportLeadsRequest(BaseModel):
    company_ids: list[str] = Field(..., min_length=1, max_length=100)
    lead_source: LeadSource = "radar"
    default_status: CrmStage = "new"
    default_priority: LeadPriority = "medium"


class ImportLeadsResponse(BaseModel):
    imported_count: int
    skipped_duplicate_count: int
    missing_ids: list[str]
    imported_lead_ids: list[str]


class LeadUpdateRequest(BaseModel):
    company_name: str | None = Field(default=None, min_length=2, max_length=255)
    industry: str | None = Field(default=None, max_length=120)
    website_url: str | None = Field(default=None, max_length=1000)
    country: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=120)
    business_email: str | None = Field(default=None, max_length=320)
    business_phone: str | None = Field(default=None, max_length=60)
    contact_source: str | None = Field(default=None, max_length=1000)
    opportunity_score: int | None = Field(default=None, ge=0, le=100)
    opportunity_evidence: str | None = Field(default=None, max_length=4000)
    priority: LeadPriority | None = None
    tags: list[str] | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=4000)
    next_follow_up_at: datetime | None = None
    is_archived: bool | None = None


class LeadStatusChangeRequest(BaseModel):
    status: CrmStage
    note: str | None = Field(default=None, max_length=1000)
    lost_reason: str | None = Field(default=None, max_length=1000)


class LeadNoteCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class FollowUpCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    due_at: datetime
    notes: str | None = Field(default=None, max_length=2000)


class FollowUpUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    due_at: datetime | None = None
    status: FollowUpStatus | None = None
    notes: str | None = Field(default=None, max_length=2000)


class DraftGenerateRequest(BaseModel):
    template_key: DraftTemplateKey
    custom_note: str | None = Field(default=None, max_length=1500)
    recipient_address: str | None = Field(default=None, max_length=320)
    save: bool = False


class DraftSaveRequest(BaseModel):
    template_key: str | None = Field(default="manual", max_length=60)
    recipient_address: str | None = Field(default=None, max_length=320)
    subject: str = Field(..., min_length=2, max_length=255)
    body: str = Field(..., min_length=10, max_length=15000)
    generator_type: Literal["template", "ollama", "manual"] = "template"
    personalization_facts: dict[str, Any] | None = None


class DraftUpdateRequest(BaseModel):
    recipient_address: str | None = Field(default=None, max_length=320)
    subject: str | None = Field(default=None, min_length=2, max_length=255)
    body: str | None = Field(default=None, min_length=5, max_length=15000)
    approval_status: ApprovalStatus | None = None
    consent_verified: bool | None = None
    suppress_reason: str | None = Field(default=None, max_length=255)


class DraftMarkSentRequest(BaseModel):
    confirm_manually_sent: bool = Field(..., description="Must be true to record manual sending.")
    sent_note: str | None = Field(default=None, max_length=1000)
    advance_status_to: Literal["contacted", "proposal_sent", "none"] = "contacted"


class LeadNoteResponse(BaseModel):
    id: str
    lead_id: str
    content: str
    author: str
    created_at: datetime


class StatusHistoryResponse(BaseModel):
    id: str
    lead_id: str
    previous_status: str | None = None
    new_status: str
    note: str | None = None
    changed_by: str
    changed_at: datetime


class FollowUpTaskResponse(BaseModel):
    id: str
    lead_id: str
    company_id: str
    company_name: str | None = None
    title: str
    due_at: datetime
    status: FollowUpStatus
    notes: str | None = None
    completed_at: datetime | None = None
    is_overdue: bool = False
    created_at: datetime


class CommunicationEventResponse(BaseModel):
    id: str
    lead_id: str
    company_id: str
    event_type: str
    summary: str
    details_json: dict[str, Any] | None = None
    actor: str
    occurred_at: datetime


class OutreachDraftResponse(BaseModel):
    id: str
    company_id: str
    crm_lead_id: str | None = None
    channel: str
    recipient_address: str | None = None
    source_url: str | None = None
    template_key: str | None = None
    version_number: int
    personalization_facts: dict[str, Any] | None = None
    subject: str
    body: str
    generator_type: str
    approval_status: ApprovalStatus
    consent_verified: bool
    approved_by: str | None = None
    approved_at: datetime | None = None
    marked_sent_at: datetime | None = None
    sent_note: str | None = None
    suppress_reason: str | None = None
    is_mock: bool
    created_at: datetime
    updated_at: datetime


class DraftPreviewResponse(BaseModel):
    template_key: str
    generator_type: str
    recipient_address: str | None = None
    subject: str
    body: str
    personalization_mode: Literal["evidence_grounded", "general"]
    personalization_facts: dict[str, Any]
    warnings: list[str]
    saved_draft: OutreachDraftResponse | None = None


class CrmLeadResponse(BaseModel):
    id: str
    company_id: str
    company_name: str
    industry: str | None = None
    website_url: str | None = None
    country: str
    city: str
    business_email: str | None = None
    business_phone: str | None = None
    contact_source: str | None = None
    lead_source: str
    opportunity_score: int | None = None
    opportunity_evidence: str | None = None
    status: CrmStage
    priority: LeadPriority
    tags: list[str]
    notes: str | None = None
    is_archived: bool
    is_mock: bool
    last_contacted_at: datetime | None = None
    next_follow_up_at: datetime | None = None
    converted_at: datetime | None = None
    lost_reason: str | None = None
    draft_count: int = 0
    pending_follow_ups: int = 0
    created_at: datetime
    updated_at: datetime


class CrmLeadListResponse(BaseModel):
    items: list[CrmLeadResponse]
    total: int
    limit: int
    offset: int
    filters: dict[str, list[str]]


class CrmLeadDetailResponse(CrmLeadResponse):
    status_history: list[StatusHistoryResponse]
    follow_up_tasks: list[FollowUpTaskResponse]
    lead_notes: list[LeadNoteResponse]
    drafts: list[OutreachDraftResponse]
    communication_events: list[CommunicationEventResponse]
    available_facts: dict[str, Any]


class ChartDatum(BaseModel):
    label: str
    count: int


class CrmDashboardResponse(BaseModel):
    total_leads: int
    new_leads: int
    qualified_leads: int
    contacted_leads: int
    interested_leads: int
    follow_ups_due: int
    converted_clients: int
    lost_opportunities: int
    conversion_rate: float
    leads_by_industry: list[ChartDatum]
    leads_by_country: list[ChartDatum]
    leads_by_status: list[ChartDatum]
    monthly_discovery: list[ChartDatum]
    overdue_follow_ups: list[FollowUpTaskResponse]
    upcoming_follow_ups: list[FollowUpTaskResponse]


class TemplateOption(BaseModel):
    key: str
    label: str
    description: str
    recommended_for: str


class TemplatesCatalogResponse(BaseModel):
    templates: list[TemplateOption]
    ollama_available: bool
    ollama_notice: str
    safety_notice: str


class ImportableCompanyItem(BaseModel):
    company_id: str
    company_name: str
    industry: str | None = None
    country: str
    city: str
    website_url: str | None = None
    public_email: str | None = None
    public_phone: str | None = None
    radar_score: int | None = None
    radar_tier: str | None = None
    is_mock: bool
    saved_to_crm: bool


class ImportableCompaniesResponse(BaseModel):
    items: list[ImportableCompanyItem]
    total: int
