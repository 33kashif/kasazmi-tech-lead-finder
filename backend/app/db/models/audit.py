"""WebsiteAudit ORM model storing historical, explainable website audit snapshots."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company


class WebsiteAudit(TimestampMixin, Base):
    """Historical snapshot of a company's website health audit (never overwritten)."""

    __tablename__ = "website_audits"
    __table_args__ = (
        CheckConstraint(
            "audit_engine IN ('httpx', 'playwright', 'lighthouse', 'pagespeed', 'composite', 'mock')",
            name="audit_engine_valid",
        ),
        CheckConstraint(
            "audit_status IN ('queued', 'running', 'completed', 'partial', 'failed', 'blocked')",
            name="audit_status_valid",
        ),
        CheckConstraint(
            "overall_health_score IS NULL OR (overall_health_score >= 0 AND overall_health_score <= 100)",
            name="overall_health_score_range",
        ),
        CheckConstraint(
            "mobile_score IS NULL OR (mobile_score >= 0 AND mobile_score <= 100)",
            name="mobile_score_range",
        ),
        CheckConstraint(
            "performance_score IS NULL OR (performance_score >= 0 AND performance_score <= 100)",
            name="performance_score_range",
        ),
        CheckConstraint(
            "seo_score IS NULL OR (seo_score >= 0 AND seo_score <= 100)",
            name="seo_score_range",
        ),
        CheckConstraint(
            "accessibility_score IS NULL OR (accessibility_score >= 0 AND accessibility_score <= 100)",
            name="accessibility_score_range",
        ),
        CheckConstraint(
            "best_practices_score IS NULL OR (best_practices_score >= 0 AND best_practices_score <= 100)",
            name="best_practices_score_range",
        ),
        CheckConstraint("broken_links_count >= 0", name="broken_links_non_negative"),
        CheckConstraint(
            "redirect_count >= 0",
            name="redirect_count_non_negative",
        ),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="duration_ms_non_negative",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audited_url: Mapped[str] = mapped_column(String(1000), nullable=False, index=True)
    final_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    audit_engine: Mapped[str] = mapped_column(String(30), nullable=False, default="composite")
    audit_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="completed",
        index=True,
    )

    is_reachable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redirect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    response_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    resource_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    has_https: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ssl_valid: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ssl_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    mobile_friendly: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    robots_allowed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    sitemap_found: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    overall_health_score: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    mobile_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    performance_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    seo_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accessibility_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    best_practices_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    broken_links_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    detected_tech: Mapped[list[str] | dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    issues_json: Mapped[list[dict[str, Any]] | dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    security_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    seo_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    mobile_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    performance_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    recommendations_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    checks_summary_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)

    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    report_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    audited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    company: Mapped[Company] = relationship(back_populates="website_audits")
