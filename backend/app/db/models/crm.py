"""Phase 8 CRM ORM models: leads, status history, follow-up tasks, notes, and communication timeline."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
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
    from app.db.models.outreach import OutreachDraft

CRM_PIPELINE_STAGES: tuple[str, ...] = (
    "new",
    "researching",
    "qualified",
    "contacted",
    "follow_up_required",
    "interested",
    "proposal_sent",
    "negotiation",
    "converted",
    "lost",
)


class CrmLead(TimestampMixin, Base):
    """Internal CRM potential-client record linked 1:1 with a discovered or manual company."""

    __tablename__ = "crm_leads"
    __table_args__ = (
        CheckConstraint(
            "status IN ("
            "'new', 'researching', 'qualified', 'contacted', 'follow_up_required', "
            "'interested', 'proposal_sent', 'negotiation', 'converted', 'lost')",
            name="crm_lead_status_valid",
        ),
        CheckConstraint(
            "priority IN ('high', 'medium', 'low')",
            name="crm_lead_priority_valid",
        ),
        CheckConstraint(
            "opportunity_score IS NULL OR (opportunity_score >= 0 AND opportunity_score <= 100)",
            name="crm_lead_score_range",
        ),
        CheckConstraint(
            "lead_source IN ('manual', 'radar', 'osm_discovery', 'public_opportunity', 'contact_intel')",
            name="crm_lead_source_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    website_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    country: Mapped[str] = mapped_column(String(100), nullable=False, default="", index=True)
    city: Mapped[str] = mapped_column(String(120), nullable=False, default="", index=True)

    business_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    business_phone: Mapped[str | None] = mapped_column(String(60), nullable=True)
    contact_source: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    lead_source: Mapped[str] = mapped_column(String(40), nullable=False, default="manual", index=True)
    opportunity_score: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    opportunity_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium", index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lost_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    company: Mapped[Company] = relationship()
    status_history: Mapped[list[LeadStatusHistory]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    follow_up_tasks: Mapped[list[FollowUpTask]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    communication_events: Mapped[list[CommunicationEvent]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    lead_notes: Mapped[list[LeadNote]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    drafts: Mapped[list[OutreachDraft]] = relationship(back_populates="crm_lead")


class LeadStatusHistory(Base):
    """Append-only history of CRM pipeline stage transitions."""

    __tablename__ = "lead_status_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("crm_leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by: Mapped[str] = mapped_column(String(100), nullable=False, default="local_user")
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    lead: Mapped[CrmLead] = relationship(back_populates="status_history")


class FollowUpTask(TimestampMixin, Base):
    """Actionable follow-up reminder scheduled for a CRM lead."""

    __tablename__ = "follow_up_tasks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'completed', 'cancelled')",
            name="follow_up_status_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("crm_leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    lead: Mapped[CrmLead] = relationship(back_populates="follow_up_tasks")
    company: Mapped[Company] = relationship()


class CommunicationEvent(Base):
    """Chronological timeline of every CRM, outreach, follow-up, and stage event."""

    __tablename__ = "communication_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ("
            "'lead_created', 'lead_updated', 'contact_updated', 'draft_created', "
            "'email_sent_manual', 'follow_up_scheduled', 'follow_up_completed', "
            "'status_changed', 'note_added', 'proposal_sent', "
            "'deal_converted', 'deal_lost', 'lead_archived', 'lead_restored')",
            name="comm_event_type_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("crm_leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    actor: Mapped[str] = mapped_column(String(100), nullable=False, default="local_user")
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    lead: Mapped[CrmLead] = relationship(back_populates="communication_events")
    company: Mapped[Company] = relationship()


class LeadNote(Base):
    """Timestamped internal note attached to a CRM lead."""

    __tablename__ = "lead_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    lead_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("crm_leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str] = mapped_column(String(100), nullable=False, default="local_user")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    lead: Mapped[CrmLead] = relationship(back_populates="lead_notes")
