"""Pydantic validation schemas for Company CRUD endpoints."""

from datetime import date, datetime
import re
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

WebsiteStatus = Literal["unchecked", "active", "none_found", "broken"]
CrmStage = Literal["new", "reviewing", "qualified", "draft_ready", "contacted", "won", "lost"]

_BASIC_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("website_url must be a valid http:// or https:// URL.")
    return cleaned


def _validate_email(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if not _BASIC_EMAIL_RE.match(cleaned):
        raise ValueError("public_contact_email must be a valid email address.")
    return cleaned


class CompanyBase(BaseModel):
    """Shared validated fields for creating and returning companies."""

    legal_name: str = Field(..., min_length=1, max_length=255)
    industry: str | None = Field(default=None, max_length=120)
    country: str = Field(default="", max_length=100)
    city: str = Field(default="", max_length=120)
    full_address: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    osm_id: str | None = Field(default=None, max_length=100)
    registry_number: str | None = Field(default=None, max_length=100)
    website_url: str | None = Field(default=None, max_length=1000)
    website_status: WebsiteStatus = "unchecked"
    incorporated_date: date | None = None
    public_contact_email: str | None = Field(default=None, max_length=320)
    public_phone: str | None = Field(default=None, max_length=50)
    crm_stage: CrmStage = "new"
    do_not_contact: bool = False
    is_mock: bool = False
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("legal_name")
    @classmethod
    def check_legal_name_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("legal_name cannot be blank.")
        return cleaned

    @field_validator("website_url")
    @classmethod
    def check_website_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)

    @field_validator("public_contact_email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        return _validate_email(value)


class CompanyCreate(CompanyBase):
    """Request body for POST /api/v1/companies."""


class CompanyUpdate(BaseModel):
    """Partial request body for PATCH /api/v1/companies/{company_id}."""

    model_config = ConfigDict(extra="forbid")

    legal_name: str | None = Field(default=None, min_length=1, max_length=255)
    industry: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=120)
    full_address: str | None = Field(default=None, max_length=1000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    osm_id: str | None = Field(default=None, max_length=100)
    registry_number: str | None = Field(default=None, max_length=100)
    website_url: str | None = Field(default=None, max_length=1000)
    website_status: WebsiteStatus | None = None
    incorporated_date: date | None = None
    public_contact_email: str | None = Field(default=None, max_length=320)
    public_phone: str | None = Field(default=None, max_length=50)
    crm_stage: CrmStage | None = None
    do_not_contact: bool | None = None
    is_mock: bool | None = None
    notes: str | None = Field(default=None, max_length=5000)

    @field_validator("legal_name")
    @classmethod
    def check_legal_name_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("legal_name cannot be blank.")
        return cleaned

    @field_validator("website_url")
    @classmethod
    def check_website_url(cls, value: str | None) -> str | None:
        return _validate_http_url(value)

    @field_validator("public_contact_email")
    @classmethod
    def check_email(cls, value: str | None) -> str | None:
        return _validate_email(value)


class CompanyRead(CompanyBase):
    """Response representation of a stored Company."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    normalized_name: str
    website_domain: str | None = None
    created_at: datetime
    updated_at: datetime


class CompanyDetailResponse(CompanyRead):
    """Single-company response enriched with linked child record counts."""

    sources_count: int = 0
    audits_count: int = 0
    signals_count: int = 0
    scores_count: int = 0
    drafts_count: int = 0


class CompanyListResponse(BaseModel):
    """Paginated response returned by GET /api/v1/companies."""

    items: list[CompanyRead]
    total: int
    limit: int
    offset: int
