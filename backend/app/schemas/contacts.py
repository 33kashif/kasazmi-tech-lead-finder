"""Pydantic schemas for Phase 7 Public Business Contact Intelligence."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ContactType = Literal[
    "general_email",
    "sales_email",
    "inquiry_email",
    "business_phone",
    "whatsapp_business",
    "contact_page",
    "social_link",
    "business_address",
]

VerificationStatus = Literal[
    "publicly_listed",
    "format_valid",
    "domain_verified",
    "website_verified",
    "unverified",
    "outdated",
]

ConfidenceLevel = Literal["high", "medium", "low"]

ContactSourceType = Literal[
    "official_website",
    "contact_page",
    "about_page",
    "osm",
    "public_directory",
    "manual",
    "mock",
]

PreferredChannel = Literal[
    "email",
    "phone",
    "whatsapp_business",
    "contact_page",
    "social_link",
    "none",
]

ContactSortBy = Literal[
    "company_name",
    "recently_verified",
    "recently_discovered",
    "contacts_count",
]


class ContactSourceResponse(BaseModel):
    id: str
    source_type: str
    source_url: str
    evidence_excerpt: str | None = None
    discovered_at: datetime


class ContactVerificationResponse(BaseModel):
    id: str
    previous_status: str | None = None
    new_status: str
    method: str
    note: str | None = None
    checked_at: datetime


class BusinessContactResponse(BaseModel):
    id: str
    company_id: str
    contact_type: ContactType
    contact_value: str
    normalized_value: str
    platform_label: str | None = None
    verification_status: VerificationStatus
    confidence_level: ConfidenceLevel
    is_preferred: bool
    is_manually_edited: bool
    notes: str | None = None
    discovered_at: datetime
    last_verified_at: datetime | None = None
    is_mock: bool
    sources: list[ContactSourceResponse] = Field(default_factory=list)
    verifications: list[ContactVerificationResponse] = Field(default_factory=list)


class ContactCompanySummary(BaseModel):
    company_id: str
    company_name: str
    industry: str | None = None
    country: str
    city: str
    website_url: str | None = None
    website_domain: str | None = None
    primary_email: str | None = None
    primary_phone: str | None = None
    whatsapp_business: str | None = None
    contact_page_url: str | None = None
    top_verification_status: VerificationStatus | None = None
    primary_source_url: str | None = None
    last_verified_at: datetime | None = None
    total_contacts: int
    email_count: int
    phone_count: int
    social_count: int
    preferred_contact_channel: str | None = None
    contacted_at: datetime | None = None
    saved_to_crm: bool
    is_mock: bool


class ContactSummaryStats(BaseModel):
    total_companies: int
    companies_with_email: int
    companies_with_phone: int
    companies_with_whatsapp: int
    companies_with_contact_page: int
    total_contact_records: int
    domain_or_website_verified: int


class ContactDirectoryResponse(BaseModel):
    items: list[ContactCompanySummary]
    total: int
    limit: int
    offset: int
    stats: ContactSummaryStats
    filters: dict[str, list[str]]
    verification_notice: str


class CompanyContactProfileResponse(BaseModel):
    company_id: str
    company_name: str
    industry: str | None = None
    country: str
    city: str
    full_address: str | None = None
    website_url: str | None = None
    website_domain: str | None = None
    registry_number: str | None = None
    crm_stage: str
    saved_to_crm: bool
    do_not_contact: bool
    preferred_contact_channel: str | None = None
    contacted_at: datetime | None = None
    notes: str | None = None
    is_mock: bool
    contacts: list[BusinessContactResponse]
    history: list[ContactVerificationResponse]
    verification_notice: str


class EnrichContactsRequest(BaseModel):
    use_cache: bool = True


class EnrichContactsResponse(BaseModel):
    company_id: str
    company_name: str
    osm_contacts_checked: int
    contacts_created: int
    contacts_updated: int
    contacts_skipped_manual: int
    duplicates_merged: int
    pages_visited: list[str]
    pages_from_cache: list[str]
    robots_blocked_urls: list[str]
    warnings: list[str]
    skipped_reason: str | None = None
    total_contacts_now: int


class ManualContactCreateRequest(BaseModel):
    contact_type: ContactType
    contact_value: str = Field(..., min_length=3, max_length=1000)
    source_url: str = Field(..., min_length=5, max_length=1000)
    source_type: ContactSourceType = "manual"
    platform_label: str | None = Field(default=None, max_length=80)
    verification_status: VerificationStatus = "publicly_listed"
    confidence_level: ConfidenceLevel = "medium"
    is_preferred: bool = False
    notes: str | None = Field(default=None, max_length=2000)
    evidence_excerpt: str | None = Field(default=None, max_length=500)


class ContactUpdateRequest(BaseModel):
    contact_value: str | None = Field(default=None, min_length=3, max_length=1000)
    verification_status: VerificationStatus | None = None
    confidence_level: ConfidenceLevel | None = None
    platform_label: str | None = Field(default=None, max_length=80)
    is_preferred: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)
    verification_note: str | None = Field(default=None, max_length=500)


class CompanyCrmPrepUpdateRequest(BaseModel):
    preferred_contact_channel: PreferredChannel | None = None
    contacted: bool | None = None
    saved_to_crm: bool | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ContactHistoryResponse(BaseModel):
    company_id: str
    company_name: str
    enrichment_runs: list[dict[str, object]]
    verification_events: list[ContactVerificationResponse]
