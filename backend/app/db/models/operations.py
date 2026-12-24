"""ScanJob and AuditLog ORM models for operational tracking and traceability."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import CompanySource


class ScanJob(TimestampMixin, Base):
    """Tracks discovery or auditing runs, counts, mode (mock/live), and errors."""

    __tablename__ = "scan_jobs"
    __table_args__ = (
        CheckConstraint(
            "scan_type IN ('osm', 'registry', 'job_feed', 'announcement', 'website_audit', 'mock_seed')",
            name="scan_type_valid",
        ),
        CheckConstraint(
            "data_mode IN ('mock', 'live')",
            name="data_mode_valid",
        ),
        CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="status_valid",
        ),
        CheckConstraint("items_fetched >= 0", name="items_fetched_non_negative"),
        CheckConstraint("companies_created >= 0", name="companies_created_non_negative"),
        CheckConstraint("duplicates_merged >= 0", name="duplicates_merged_non_negative"),
        CheckConstraint("signals_created >= 0", name="signals_created_non_negative"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    scan_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    query_params: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    data_mode: Mapped[str] = mapped_column(String(10), nullable=False, default="mock")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)

    items_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    companies_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_merged: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    signals_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    company_sources: Mapped[list[CompanySource]] = relationship(back_populates="scan_job")


class AuditLog(Base):
    """Append-only record of key user/system actions for accountability."""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    actor: Mapped[str] = mapped_column(String(150), nullable=False, default="local_user")
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )


class HttpCache(Base):
    """Persistent response cache reducing repeated calls to free public APIs."""

    __tablename__ = "http_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    request_summary: Mapped[str] = mapped_column(String(500), nullable=False)
    response_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
