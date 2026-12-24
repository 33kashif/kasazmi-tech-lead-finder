"""Pydantic schemas for Phase 5 Website Auditing endpoints."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AuditStatus = Literal["queued", "running", "completed", "partial", "failed", "blocked"]
AuditFilterCategory = Literal[
    "all",
    "healthy",
    "needs_improvement",
    "critical",
    "not_completed",
]


class StartAuditRequest(BaseModel):
    company_id: str = Field(..., min_length=1, max_length=36)
    website_url: str | None = Field(default=None, max_length=1000)


class AuditSummaryItem(BaseModel):
    id: str
    company_id: str
    company_name: str
    industry: str | None = None
    city: str
    country: str
    is_mock: bool
    audited_url: str
    final_url: str | None = None
    audit_engine: str
    audit_status: AuditStatus
    is_reachable: bool | None = None
    http_status: int | None = None
    redirect_count: int = 0
    response_time_ms: int | None = None
    has_https: bool | None = None
    ssl_valid: bool | None = None
    mobile_friendly: bool | None = None
    overall_health_score: int | None = None
    performance_score: int | None = None
    seo_score: int | None = None
    mobile_score: int | None = None
    accessibility_score: int | None = None
    best_practices_score: int | None = None
    broken_links_count: int = 0
    issues_count: int = 0
    confirmed_issues_count: int = 0
    duration_ms: int | None = None
    error_message: str | None = None
    has_report: bool = False
    audited_at: datetime


class AuditDetailResponse(AuditSummaryItem):
    page_size_bytes: int | None = None
    resource_count: int | None = None
    ssl_expires_at: date | None = None
    robots_allowed: bool | None = None
    sitemap_found: bool | None = None
    detected_tech: list[str] | dict[str, Any] | None = None
    issues_json: list[dict[str, Any]] | dict[str, Any] | None = None
    security_json: dict[str, Any] | None = None
    seo_json: dict[str, Any] | None = None
    mobile_json: dict[str, Any] | None = None
    performance_json: dict[str, Any] | None = None
    recommendations_json: list[dict[str, Any]] | None = None
    checks_summary_json: list[dict[str, Any]] | None = None
    radar_signals_created: list[dict[str, Any]] = Field(default_factory=list)
    radar_score: int | None = None
    radar_tier: str | None = None


class AuditStatusResponse(BaseModel):
    id: str
    company_id: str
    audited_url: str
    audit_status: AuditStatus
    overall_health_score: int | None = None
    duration_ms: int | None = None
    error_message: str | None = None
    audited_at: datetime


class AuditListResponse(BaseModel):
    items: list[AuditSummaryItem]
    total: int
    stats: dict[str, int]


class AuditHistoryResponse(BaseModel):
    company_id: str
    company_name: str
    audits: list[AuditSummaryItem]
