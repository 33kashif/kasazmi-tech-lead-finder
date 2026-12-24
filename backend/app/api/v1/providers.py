"""Provider status & connectivity probe API (NEVER exposes API keys or secrets)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.repositories.provider_repo import ProviderStatusRepository
from app.db.session import get_db
from app.services.ai.ollama_client import OllamaClient
from app.services.connectors.tavily_search import is_tavily_configured

router = APIRouter(prefix="/providers", tags=["providers"])


class ProviderStatusItem(BaseModel):
    provider_key: str
    display_name: str
    requires_api_key: bool
    connected: bool
    last_success_at: object | None = None
    last_error_at: object | None = None
    last_error_message: str | None = None
    last_http_status: int | None = None
    records_retrieved_total: int
    requests_made_total: int
    api_usage_note: str | None = None
    fix_hint: str | None = None


class ProviderProbeResponse(BaseModel):
    provider_key: str
    connected: bool
    message: str
    fix_hint: str | None = None


@router.get("/status", response_model=list[ProviderStatusItem], summary="Get live status of all real data providers")
def get_providers_status(db: Session = Depends(get_db)) -> list[ProviderStatusItem]:
    repo = ProviderStatusRepository(db)
    return [ProviderStatusItem.model_validate(item) for item in repo.list_statuses()]


@router.post("/{provider_key}/probe", response_model=ProviderProbeResponse, summary="Check provider configuration or local reachability")
async def probe_provider(provider_key: str, db: Session = Depends(get_db)) -> ProviderProbeResponse:
    repo = ProviderStatusRepository(db)
    statuses = {s["provider_key"]: s for s in repo.list_statuses()}
    if provider_key not in statuses:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown provider key.")

    if provider_key == "tavily_search":
        if is_tavily_configured():
            return ProviderProbeResponse(
                provider_key=provider_key,
                connected=True,
                message="TAVILY_API_KEY is configured in backend/.env (key value kept private). Run a Tavily search in Discovery to verify credits.",
            )
        repo.record_error(
            provider_key,
            error_message="TAVILY_API_KEY is not set in backend/.env.",
            connected=False,
        )
        return ProviderProbeResponse(
            provider_key=provider_key,
            connected=False,
            message="Disconnected: TAVILY_API_KEY is not configured in backend/.env.",
            fix_hint=statuses[provider_key]["fix_hint"],
        )

    if provider_key == "ollama_local":
        st = await OllamaClient().check_status()
        if st.ollama_running and st.model_available:
            repo.record_success(provider_key, records_retrieved=0, http_status=200)
            return ProviderProbeResponse(
                provider_key=provider_key,
                connected=True,
                message=f"Ollama is running locally and model '{st.selected_model}' is available.",
            )
        repo.record_error(
            provider_key,
            error_message=st.error_message or "Ollama is not running.",
            connected=False,
        )
        return ProviderProbeResponse(
            provider_key=provider_key,
            connected=False,
            message=st.error_message or "Ollama is offline (fallback engine remains active).",
            fix_hint=statuses[provider_key]["fix_hint"],
        )

    settings = get_settings()
    if provider_key == "osm_overpass":
        return ProviderProbeResponse(
            provider_key=provider_key,
            connected=True,
            message=f"Ready (no API key required). Endpoint allowlisted: {settings.overpass_api_url}",
            fix_hint=statuses[provider_key]["fix_hint"],
        )

    return ProviderProbeResponse(
        provider_key=provider_key,
        connected=True,
        message="Local zero-budget engine ready (no API key required).",
        fix_hint=statuses[provider_key]["fix_hint"],
    )
