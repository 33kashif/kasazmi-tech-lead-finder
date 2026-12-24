"""WebsiteAudit ORM model storing technical audit snapshots."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company


class WebsiteAudit(TimestampMixin, Base):
    """Historical snapshot of a company's website health check."""

    __tablename__ = "website_audits"
    __table_args__ = (
        CheckConstraint(
            "audit_engine IN ('httpx', 'playwright', 'lighthouse', 'pagespeed', 'mock')",
            name="audit_engine_valid",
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
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    audited_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    audit_engine: Mapped[str] = mapped_column(String(30), nullable=False, default="httpx")

    is_reachable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_https: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ssl_valid: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ssl_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    mobile_friendly: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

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
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    audited_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    company: Mapped[Company] = relationship(back_populates="website_audits")
