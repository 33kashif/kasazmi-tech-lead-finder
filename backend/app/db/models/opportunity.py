"""PublicOpportunity ORM model storing evidence-backed hiring, project, and growth signals."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company
    from app.db.models.radar import OpportunitySignal


class PublicOpportunity(TimestampMixin, Base):
    """Publicly sourced evidence indicating potential demand for digital services."""

    __tablename__ = "public_opportunities"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "opportunity_type",
            "source_url",
            name="company_opp_type_source",
        ),
        CheckConstraint(
            "opportunity_type IN ("
            "'developer_hiring', 'website_development', 'software_development', "
            "'website_redesign', 'ecommerce_development', 'business_expansion', "
            "'technology_modernization')",
            name="opportunity_type_valid",
        ),
        CheckConstraint(
            "source_type IN ('job_feed', 'rss_announcement', 'career_page', 'tender_feed', 'manual', 'mock')",
            name="opp_source_type_valid",
        ),
        CheckConstraint(
            "confidence_level IN ('high', 'medium', 'low')",
            name="confidence_level_valid",
        ),
        CheckConstraint(
            "confidence_score >= 0 AND confidence_score <= 1",
            name="opp_confidence_score_range",
        ),
        CheckConstraint(
            "verification_status IN ('confirmed_evidence', 'inferred_opportunity', 'unverified', 'expired', 'mock')",
            name="verification_status_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    radar_signal_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("opportunity_signals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    opportunity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    radar_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contributes_to_score: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    short_description: Mapped[str] = mapped_column(Text, nullable=False)
    classification_reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    source_name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="job_feed")
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)

    country: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="")

    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    confidence_level: Mapped[str] = mapped_column(String(20), nullable=False, default="medium", index=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    verification_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="unverified",
        index=True,
    )
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    company: Mapped[Company] = relationship()
    radar_signal: Mapped[OpportunitySignal | None] = relationship()
