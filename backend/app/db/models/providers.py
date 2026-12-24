"""ProviderStatus ORM model tracking real external data provider health & usage."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utc_now


class ProviderStatus(Base):
    """Durable operational status for each real external data provider (zero secrets stored)."""

    __tablename__ = "provider_status"

    provider_key: Mapped[str] = mapped_column(String(50), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    requires_api_key: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)

    records_retrieved_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    requests_made_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    api_usage_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fix_hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
