"""OpportunitySignal and OpportunityScore ORM models powering Opportunity Radar."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company


class OpportunitySignal(TimestampMixin, Base):
    """Individual verifiable clue detected for a company by Opportunity Radar."""

    __tablename__ = "opportunity_signals"
    __table_args__ = (
        CheckConstraint(
            "category IN ('newly_established', 'no_website', 'outdated_website', 'hiring_dev', 'growth_signal')",
            name="signal_category_valid",
        ),
        CheckConstraint("base_points >= 0", name="base_points_non_negative"),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="confidence_range",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    signal_code: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    evidence_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)

    base_points: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company: Mapped[Company] = relationship(back_populates="opportunity_signals")


class OpportunityScore(TimestampMixin, Base):
    """Calculated deterministic 0-100 Opportunity Radar score snapshot."""

    __tablename__ = "opportunity_scores"
    __table_args__ = (
        CheckConstraint(
            "total_score >= 0 AND total_score <= 100",
            name="total_score_range",
        ),
        CheckConstraint(
            "priority_tier IN ('hot', 'warm', 'watch')",
            name="priority_tier_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    total_score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    priority_tier: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    analysis_engine: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="deterministic-rules",
    )
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_service: Mapped[str | None] = mapped_column(String(255), nullable=True)
    scoring_version: Mapped[str] = mapped_column(String(50), nullable=False, default="v1")

    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    company: Mapped[Company] = relationship(back_populates="opportunity_scores")
