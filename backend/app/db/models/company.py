"""Company and CompanySource ORM models."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.audit import WebsiteAudit
    from app.db.models.operations import ScanJob
    from app.db.models.outreach import OutreachDraft
    from app.db.models.radar import OpportunityScore, OpportunitySignal


class Company(TimestampMixin, Base):
    """Master record for a real (or clearly labeled mock) discovered business."""

    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint(
            "normalized_name",
            "country",
            "city",
            name="norm_name_location",
        ),
        CheckConstraint(
            "website_status IN ('unchecked', 'active', 'none_found', 'broken')",
            name="website_status_valid",
        ),
        CheckConstraint(
            "crm_stage IN ('new', 'reviewing', 'qualified', 'draft_ready', 'contacted', 'won', 'lost')",
            name="crm_stage_valid",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="latitude_range",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="longitude_range",
        ),
        CheckConstraint(
            "data_status IN ('REAL', 'MOCK', 'TEST')",
            name="data_status_valid",
        ),
        Index("ix_companies_location", "country", "city"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True)

    country: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    full_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)

    osm_id: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    registry_number: Mapped[str | None] = mapped_column(String(100), nullable=True)

    website_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    website_domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    website_status: Mapped[str] = mapped_column(String(30), nullable=False, default="unchecked")
    incorporated_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    public_contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    public_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)

    crm_stage: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)
    saved_to_crm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    data_status: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        default="REAL",
        server_default="REAL",
        index=True,
    )
    business_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    manually_edited_fields: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    preferred_contact_channel: Mapped[str | None] = mapped_column(String(30), nullable=True)
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    sources: Mapped[list[CompanySource]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    website_audits: Mapped[list[WebsiteAudit]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    opportunity_signals: Mapped[list[OpportunitySignal]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    opportunity_scores: Mapped[list[OpportunityScore]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    outreach_drafts: Mapped[list[OutreachDraft]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class CompanySource(TimestampMixin, Base):
    """Provenance record tying every discovered fact to a verifiable source URL."""

    __tablename__ = "company_sources"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "source_type",
            "source_url",
            name="company_source_url",
        ),
        CheckConstraint(
            "source_type IN ('registry', 'osm', 'search', 'job_feed', 'announcement', 'website', 'manual', 'mock')",
            name="source_type_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scan_job_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("scan_jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    attribution_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_excerpt: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    company: Mapped[Company] = relationship(back_populates="sources")
    scan_job: Mapped[ScanJob | None] = relationship(back_populates="company_sources")
