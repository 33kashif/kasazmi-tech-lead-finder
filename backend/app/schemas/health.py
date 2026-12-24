"""Schemas describing backend health and architecture status."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Returned by GET /api/v1/health so the frontend can verify connectivity."""

    status: Literal["ok"] = "ok"
    app_name: str
    version: str
    environment: Literal["development", "testing", "production"]
    data_mode: Literal["mock", "live"]
    phase: int = Field(default=1, ge=1)
    budget_mode: Literal["zero-budget"] = "zero-budget"
    database_status: str
    ai_engine: str
    ollama_enabled: bool
    timestamp_utc: str
    message: str


class RootResponse(BaseModel):
    """Friendly response for GET /."""

    service: str
    version: str
    health_endpoint: str
    docs_endpoint: str


class PhaseSummary(BaseModel):
    """Roadmap status item shown in the Phase 1 dashboard."""

    number: int
    title: str
    status: Literal["complete", "in_progress", "planned"]
    summary: str


class RoadmapResponse(BaseModel):
    """Returned by GET /api/v1/roadmap."""

    current_phase: int
    zero_budget: bool = True
    phases: list[PhaseSummary]
