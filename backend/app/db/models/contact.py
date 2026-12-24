"""BusinessContact, ContactSource, and ContactVerification ORM models (Phase 7)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company


class BusinessContact(TimestampMixin, Base):
    """Publicly available business-level contact detail linked to a company."""

    __tablename__ = "business_contacts"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "contact_type",
            "normalized_value",
            name="company_contact_unique",
        ),
        CheckConstraint(
            "contact_type IN ("
            "'general_email', 'sales_email', 'inquiry_email', "
            "'business_phone', 'whatsapp_business', 'contact_page', "
            "'social_link', 'business_address')",
            name="contact_type_valid",
        ),
        CheckConstraint(
            "verification_status IN ("
            "'publicly_listed', 'format_valid', 'domain_verified', "
            "'website_verified', 'unverified', 'outdated')",
            name="contact_verification_status_valid",
        ),
        CheckConstraint(
            "confidence_level IN ('high', 'medium', 'low')",
            name="contact_confidence_level_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contact_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    contact_value: Mapped[str] = mapped_column(String(1000), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    platform_label: Mapped[str | None] = mapped_column(String(80), nullable=True)

    verification_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="publicly_listed",
        index=True,
    )
    confidence_level: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    is_preferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_manually_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    company: Mapped[Company] = relationship()
    sources: Mapped[list[ContactSource]] = relationship(
        back_populates="contact",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    verifications: Mapped[list[ContactVerification]] = relationship(
        back_populates="contact",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ContactSource(Base):
    """Provenance record showing exactly where a business contact was publicly published."""

    __tablename__ = "contact_sources"
    __table_args__ = (
        UniqueConstraint("contact_id", "source_url", name="contact_source_url"),
        CheckConstraint(
            "source_type IN ("
            "'official_website', 'contact_page', 'about_page', "
            "'osm', 'public_directory', 'manual', 'mock')",
            name="contact_source_type_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    contact_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("business_contacts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    evidence_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    contact: Mapped[BusinessContact] = relationship(back_populates="sources")


class ContactVerification(Base):
    """Append-only verification status history for a business contact."""

    __tablename__ = "contact_verifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    contact_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("business_contacts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    new_status: Mapped[str] = mapped_column(String(30), nullable=False)
    method: Mapped[str] = mapped_column(String(60), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    contact: Mapped[BusinessContact] = relationship(back_populates="verifications")
