"""Pydantic schemas for Phase 4 OpenStreetMap Business Discovery endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

IndustryKey = Literal[
    "security",
    "cleaning",
    "maintenance",
    "construction",
    "real_estate",
    "logistics",
]

WebsiteFilter = Literal["all", "available", "not_found"]
ContactFilter = Literal["all", "any", "email", "phone"]
DataFilter = Literal["real", "mock", "all"]


class AreaPresetItem(BaseModel):
    id: str
    label: str
    city: str
    country: str
    latitude: float
    longitude: float
    default_radius_km: float


class IndustryOptionItem(BaseModel):
    key: IndustryKey
    label: str


class DiscoveryMetaResponse(BaseModel):
    default_country: str
    default_area_id: str
    areas: list[AreaPresetItem]
    industries: list[IndustryOptionItem]
    attribution_text: str
    license_url: str
    completeness_notice: str
    rate_limit: dict[str, int | float | str]


class DiscoverRequest(BaseModel):
    area_id: str | None = Field(default=None, max_length=64)
    city: str = Field(default="Dubai", min_length=1, max_length=120)
    country: str = Field(default="UAE", min_length=1, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float = Field(default=3.0, ge=0.5, le=15.0)
    industries: list[IndustryKey] = Field(default_factory=list)
    business_name: str | None = Field(default=None, max_length=100)
    provider: Literal["osm", "tavily", "both"] = "osm"
    use_cache: bool = True
    max_elements: int = Field(default=120, ge=10, le=250)

    @model_validator(mode="after")
    def ensure_area_or_coordinates(self) -> "DiscoverRequest":
        if not self.area_id and (self.latitude is None or self.longitude is None):
            raise ValueError("Provide either area_id or both latitude and longitude.")
        return self


class DiscoverRunResponse(BaseModel):
    scan_job_id: str
    from_cache: bool
    query_summary: str
    attribution_text: str
    license_url: str
    completeness_notice: str
    items_fetched: int
    companies_created: int
    companies_updated: int
    duplicates_skipped: int
    signals_created: int
    scores_calculated: int
    discovered_at: datetime
    providers_used: list[dict[str, object]] = Field(default_factory=list)
    provider_errors: list[dict[str, object]] = Field(default_factory=list)


class DiscoveredBusinessItem(BaseModel):
    id: str
    legal_name: str
    industry: str | None = None
    city: str
    country: str
    full_address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    website_url: str | None = None
    website_status: str
    website_status_label: str
    public_phone: str | None = None
    public_contact_email: str | None = None
    osm_id: str | None = None
    osm_source_url: str | None = None
    attribution_text: str | None = None
    crm_stage: str
    saved_to_crm: bool
    is_mock: bool
    data_status: str = "REAL"
    business_description: str | None = None
    radar_score: int | None = None
    radar_tier: str | None = None
    has_unverified_signals: bool = False
    discovered_at: datetime | None = None
    last_seen_at: datetime | None = None
    created_at: datetime


class DiscoveredBusinessListResponse(BaseModel):
    items: list[DiscoveredBusinessItem]
    total: int
    limit: int
    offset: int
    filter_options: dict[str, list[str]]
    attribution_text: str
    license_url: str


class DiscoveredBusinessDetailResponse(DiscoveredBusinessItem):
    website_domain: str | None = None
    notes: str | None = None
    manually_edited_fields: list[str]
    sources: list[dict[str, object]]
    radar_summary: str | None = None
    radar_signals: list[dict[str, object]]
    fit_score: dict[str, object] | None = None


class SaveToCrmRequest(BaseModel):
    company_ids: list[str] = Field(..., min_length=1, max_length=100)


class SaveToCrmResponse(BaseModel):
    saved_count: int
    already_saved_count: int
    missing_ids: list[str]


class DiscoveryStatsResponse(BaseModel):
    total_real_businesses: int
    total_mock_businesses: int
    with_website: int
    website_not_found: int
    with_contact_info: int
    with_email: int
    with_phone: int
    with_coordinates: int
    saved_to_crm: int
    cached_queries: int
    recent_scans: list[dict[str, object]]
    attribution_text: str
    rate_limit: dict[str, int | float | str]
