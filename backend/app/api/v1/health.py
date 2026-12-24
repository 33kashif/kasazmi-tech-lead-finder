"""Health check and roadmap status endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.db.session import check_database_connection
from app.schemas.health import HealthResponse, PhaseSummary, RoadmapResponse

router = APIRouter(tags=["system"])

ROADMAP_PHASES: list[PhaseSummary] = [
    PhaseSummary(
        number=1,
        title="Frontend & FastAPI Backend",
        status="complete",
        summary="Separate React + Vite + Tailwind UI and Python FastAPI server with health check.",
    ),
    PhaseSummary(
        number=2,
        title="SQLite Database",
        status="complete",
        summary="Modular SQLAlchemy 2.0 + Alembic schema ready for future PostgreSQL/Supabase upgrade.",
    ),
    PhaseSummary(
        number=3,
        title="Opportunity Radar (Test Data)",
        status="complete",
        summary="Core deterministic scoring engine, freshness decay, deduplication, and labeled MOCK feed.",
    ),
    PhaseSummary(
        number=4,
        title="OpenStreetMap Discovery",
        status="complete",
        summary="Cached, rate-limited Overpass API business discovery with ODbL attribution.",
    ),
    PhaseSummary(
        number=5,
        title="Website Auditing",
        status="complete",
        summary="SSRF-safe HTTPX, BeautifulSoup, optional Playwright/Lighthouse, and PDF reports.",
    ),
    PhaseSummary(
        number=6,
        title="Developer Opportunity Discovery",
        status="complete",
        summary="Public job JSON/RSS feeds, deterministic 7-category classifier, and Radar sync.",
    ),
    PhaseSummary(
        number=7,
        title="Business Contact Intelligence",
        status="complete",
        summary="Permitted public business contacts only with provenance, verification history, and zero guessing.",
    ),
    PhaseSummary(
        number=8,
        title="CRM & Local Email Drafts",
        status="complete",
        summary="10-stage Kanban CRM, live charts, follow-up tasks, communication timeline, and template email drafts (.txt/.eml).",
    ),
    PhaseSummary(
        number=9,
        title="Optional Local Ollama AI",
        status="complete",
        summary="Loopback-only optional Ollama integration with company analysis, Radar explanations, tones, chat assistant, and fallback.",
    ),
    PhaseSummary(
        number=10,
        title="Testing & Optional Deployment",
        status="complete",
        summary="End-to-end QA, security headers/CORS/path hardening, Vite chunking, Windows startup script, and deployment guides.",
    ),
]


@router.get("/health", response_model=HealthResponse, summary="Check backend health")
def get_health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Verify FastAPI is running and probe the configured SQLite/PostgreSQL database."""
    db_ok = check_database_connection()
    db_status = (
        f"{settings.database_engine_label} (connected)"
        if db_ok
        else f"{settings.database_engine_label} (unreachable)"
    )

    ai_engine = (
        f"deterministic-rules + ollama ({settings.ollama_model})"
        if settings.ollama_enabled
        else "deterministic-rules (no paid AI required)"
    )

    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        data_mode=settings.data_mode,
        phase=10,
        budget_mode="zero-budget",
        database_status=db_status,
        ai_engine=ai_engine,
        ollama_enabled=settings.ollama_enabled,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        message="Backend API is running locally in zero-budget mode.",
    )


@router.get("/roadmap", response_model=RoadmapResponse, summary="Get project phase status")
def get_roadmap() -> RoadmapResponse:
    """Expose the 10-phase zero-budget development roadmap for the UI."""
    return RoadmapResponse(current_phase=10, zero_budget=True, phases=ROADMAP_PHASES)
