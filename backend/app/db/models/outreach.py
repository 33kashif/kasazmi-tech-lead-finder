"""OutreachDraft ORM model enforcing human-approval and consent guardrails."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid

if TYPE_CHECKING:
    from app.db.models.company import Company
    from app.db.models.crm import CrmLead


class OutreachDraft(TimestampMixin, Base):
    """Local review-only outreach draft; never auto-sent without permission & approval."""

    __tablename__ = "outreach_drafts"
    __table_args__ = (
        CheckConstraint("channel IN ('email')", name="channel_valid"),
        CheckConstraint(
            "generator_type IN ('template', 'ollama', 'manual')",
            name="generator_type_valid",
        ),
        CheckConstraint(
            "approval_status IN ('draft', 'approved', 'rejected', 'suppressed')",
            name="approval_status_valid",
        ),
        # Database-level safety net: a draft cannot be marked approved unless consent is verified.
        CheckConstraint(
            "approval_status != 'approved' OR consent_verified",
            name="approved_requires_consent",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    crm_lead_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("crm_leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False, default="email")
    recipient_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    template_key: Mapped[str | None] = mapped_column(String(60), nullable=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    personalization_facts: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    generator_type: Mapped[str] = mapped_column(String(20), nullable=False, default="template")

    approval_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
        index=True,
    )
    consent_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(150), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    marked_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    suppress_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    company: Mapped[Company] = relationship(back_populates="outreach_drafts")
    crm_lead: Mapped[CrmLead | None] = relationship(back_populates="drafts")
