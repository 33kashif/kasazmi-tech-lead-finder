"""Phase 9 AiInteraction ORM model storing local AI & fallback response history."""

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

from app.db.base import Base, generate_uuid, utc_now

if TYPE_CHECKING:
    from app.db.models.company import Company


class AiInteraction(Base):
    """Stores read-only AI suggestions and deterministic fallback outputs for review."""

    __tablename__ = "ai_interactions"
    __table_args__ = (
        CheckConstraint(
            "interaction_type IN ('company_analysis', 'opportunity_explanation', 'outreach_draft', 'assistant_chat')",
            name="ai_interaction_type_valid",
        ),
        CheckConstraint(
            "engine_used IN ('ollama', 'deterministic_fallback')",
            name="ai_engine_used_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    company_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    interaction_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    prompt_summary: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source_context_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    engine_used: Mapped[str] = mapped_column(String(30), nullable=False, default="deterministic_fallback")
    model_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )

    company: Mapped[Company | None] = relationship()
