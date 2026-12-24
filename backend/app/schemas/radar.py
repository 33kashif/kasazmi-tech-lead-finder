"""Pydantic schemas for Opportunity Radar endpoints."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.services.radar.scoring import PriorityTier

SortOption = Literal["score_desc", "newest_signal"]


class CategoryScoreSummary(BaseModel):
    label: str
    cap: int
    uncapped_points: float
    points: float
    capped_out: bool
    signal_count: int


class EvaluatedSignalItem(BaseModel):
    signal_code: str
    category: str
    title: str
    evidence_summary: str | None = None
    source_url: str
    base_points: float
    confidence: float
    age_days: int
    freshness_factor: float
    expired: bool
    is_verified: bool = True
    effective_points: float
    detected_at: str


class SignalChip(BaseModel):
    category: str
    title: str
    effective_points: float
    expired: bool
    detected_at: str


class RadarOpportunityItem(BaseModel):
    company_id: str
    legal_name: str
    industry: str | None = None
    country: str
    city: str
    website_url: str | None = None
    website_status: str
    total_score: int = Field(..., ge=0, le=100)
    priority_tier: PriorityTier
    recommended_service: str | None = None
    summary_text: str | None = None
    top_signals: list[SignalChip]
    active_signal_count: int
    newest_signal_at: str | None = None
    calculated_at: datetime
    is_mock: bool
    has_duplicate_warning: bool = False


class RadarSummaryStats(BaseModel):
    total_opportunities: int
    hot_count: int
    warm_count: int
    watch_count: int
    avg_score: float
    mock_count: int
    duplicate_alerts_count: int


class RadarFilterOptions(BaseModel):
    industries: list[str]
    locations: list[str]


class RadarListResponse(BaseModel):
    items: list[RadarOpportunityItem]
    total: int
    limit: int
    offset: int
    summary: RadarSummaryStats
    filter_options: RadarFilterOptions
    scoring_weights: dict[str, int]
    contains_mock_data: bool


class CompanySourceItem(BaseModel):
    id: str
    source_type: str
    source_name: str
    source_url: str
    attribution_text: str | None = None
    is_mock: bool
    fetched_at: datetime


class WebsiteAuditSnapshot(BaseModel):
    audited_url: str
    audit_engine: str
    is_reachable: bool | None = None
    http_status: int | None = None
    has_https: bool | None = None
    ssl_valid: bool | None = None
    mobile_friendly: bool | None = None
    performance_score: int | None = None
    seo_score: int | None = None
    accessibility_score: int | None = None
    best_practices_score: int | None = None
    broken_links_count: int = 0
    detected_tech: list[str] | dict[str, Any] | None = None
    issues_json: list[dict[str, Any]] | dict[str, Any] | None = None
    is_mock: bool
    audited_at: datetime


class DuplicatePairItem(BaseModel):
    company_a_id: str
    company_a_name: str
    company_b_id: str
    company_b_name: str
    confidence: float
    match_type: str
    recommended_action: Literal["merge_candidate", "review_possible"]
    reasons: list[str]
    is_mock_pair: bool


class DuplicateListResponse(BaseModel):
    total_pairs: int
    pairs: list[DuplicatePairItem]


class RadarOpportunityDetailResponse(BaseModel):
    company_id: str
    legal_name: str
    industry: str | None = None
    country: str
    city: str
    full_address: str | None = None
    website_url: str | None = None
    website_domain: str | None = None
    website_status: str
    incorporated_date: str | None = None
    public_contact_email: str | None = None
    public_phone: str | None = None
    crm_stage: str
    notes: str | None = None
    is_mock: bool

    total_score: int
    raw_capped_sum: float
    priority_tier: PriorityTier
    analysis_engine: str
    scoring_version: str
    summary_text: str | None = None
    recommended_service: str | None = None
    calculated_at: datetime

    formula: str
    categories: dict[str, CategoryScoreSummary]
    signals: list[EvaluatedSignalItem]
    sources: list[CompanySourceItem]
    latest_audit: WebsiteAuditSnapshot | None = None
    duplicate_warnings: list[DuplicatePairItem]


class SeedMockResponse(BaseModel):
    scan_job_id: str
    dataset: str
    is_mock: bool
    companies_created: int
    companies_existing: int
    signals_upserted: int
    scores_updated: int


class RecalculateRequest(BaseModel):
    company_id: str | None = None


class RecalculateResponse(BaseModel):
    companies_scored: int
    scores_created: int
    scores_updated: int
    scoring_version: str
