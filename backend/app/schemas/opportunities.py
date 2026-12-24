"""Pydantic schemas for Phase 6 Public Hiring & Growth Opportunity Discovery."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.services.opportunities.classifier import OpportunityType

SourceKey = Literal["remoteok", "arbeitnow", "remotive", "hn_hiring"]
ConfidenceLevel = Literal["high", "medium", "low"]
VerificationStatus = Literal[
    "confirmed_evidence",
    "inferred_opportunity",
    "unverified",
    "expired",
    "mock",
]
OpportunitySort = Literal[
    "newest_discovered",
    "newest_published",
    "highest_score",
    "highest_confidence",
]


class SourceCatalogItem(BaseModel):
    key: str
    name: str
    url: str
    attribution: str
    limitations: str


class OpportunitiesMetaResponse(BaseModel):
    sources: list[SourceCatalogItem]
    categories: dict[str, str]
    policy_notice: str
    max_age_days: int
    rate_limit: dict[str, int | float | str]


class ScanOpportunitiesRequest(BaseModel):
    sources: list[SourceKey] = Field(default_factory=lambda: ["remotive", "arbeitnow"])
    custom_rss_url: str | None = Field(default=None, max_length=1000)
    default_country: str = Field(default="UAE", max_length=100)
    default_city: str = Field(default="Dubai", max_length=120)
    location_keyword: str | None = Field(default=None, max_length=100)
    use_cache: bool = True


class ScanSourceResult(BaseModel):
    source: str
    status: Literal["ok", "error"]
    from_cache: bool = False
    items_fetched: int = 0
    opportunities_created: int = 0
    duplicates_skipped: int = 0
    message: str | None = None


class ScanOpportunitiesResponse(BaseModel):
    scan_job_id: str
    results: list[ScanSourceResult]
    total_fetched: int
    total_created: int
    total_duplicates_skipped: int
    signals_synced: int
    scores_updated: int


class PublicOpportunityItem(BaseModel):
    id: str
    company_id: str
    company_name: str
    industry: str | None = None
    country: str
    city: str
    opportunity_type: OpportunityType
    opportunity_label: str
    radar_category: str | None = None
    contributes_to_score: bool
    title: str
    short_description: str
    classification_reason: str
    evidence_excerpt: str | None = None
    source_name: str
    source_type: str
    source_url: str
    published_at: datetime | None = None
    discovered_at: datetime
    expires_at: datetime | None = None
    confidence_level: ConfidenceLevel
    confidence_score: float
    verification_status: VerificationStatus
    is_mock: bool
    radar_score: int | None = None
    radar_tier: str | None = None


class PublicOpportunityDetailResponse(PublicOpportunityItem):
    company_website_url: str | None = None
    company_website_status: str
    company_crm_stage: str
    radar_summary: str | None = None
    radar_signal_points: float = 0.0
    radar_signal_expired: bool = False


class PublicOpportunitySummary(BaseModel):
    total: int
    developer_hiring: int
    website_projects: int
    software_development: int
    business_expansion: int


class PublicOpportunityListResponse(BaseModel):
    items: list[PublicOpportunityItem]
    total: int
    limit: int
    offset: int
    summary: PublicOpportunitySummary
    filter_options: dict[str, list[str]]
