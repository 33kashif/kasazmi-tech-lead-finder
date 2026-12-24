"""Repository tracking real data provider health, counts, errors & fix hints (zero secrets)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ProviderStatus
from app.services.connectors.tavily_search import is_tavily_configured

PROVIDER_DEFAULTS: dict[str, dict[str, Any]] = {
    "osm_overpass": {
        "display_name": "OpenStreetMap / Overpass API",
        "requires_api_key": False,
        "api_usage_note": "Free community API (soft cap: 60 req/day, 7-day SQLite cache).",
        "fix_hint": "No API key needed. If Overpass returns 429/504, wait 1–2 minutes or reduce search radius.",
    },
    "tavily_search": {
        "display_name": "Tavily Search API (Optional)",
        "requires_api_key": True,
        "api_usage_note": "Optional free-tier web search key in backend/.env (soft cap: 25 req/day).",
        "fix_hint": "Add TAVILY_API_KEY=<your-key> to backend/.env (never frontend/.env) and restart FastAPI.",
    },
    "website_auditor": {
        "display_name": "Website Auditor (HTTPX / BS4 / TLS)",
        "requires_api_key": False,
        "api_usage_note": "Local SSRF-safe auditor respecting robots.txt (Playwright/Lighthouse optional).",
        "fix_hint": "No key needed. Blocked sites may restrict automated access in robots.txt or firewalls.",
    },
    "public_job_feeds": {
        "display_name": "Public Job & RSS Feeds",
        "requires_api_key": False,
        "api_usage_note": "Remote OK, Arbeitnow, Remotive, HN Who Is Hiring & custom RSS (6h cache).",
        "fix_hint": "No key needed. Some public feeds rate limit bursts; retry after a short pause.",
    },
    "contact_extractor": {
        "display_name": "Public Contact Extractor",
        "requires_api_key": False,
        "api_usage_note": "Reads official sites & contact pages only (7-day cache, zero guessing).",
        "fix_hint": "No key needed. JS-only SPAs or robots.txt-blocked pages require manual review.",
    },
    "ollama_local": {
        "display_name": "Local AI — Ollama (Optional)",
        "requires_api_key": False,
        "api_usage_note": "Loopback-only inference at http://127.0.0.1:11434 (zero paid APIs).",
        "fix_hint": "Install Ollama from https://ollama.com/download, run `ollama pull llama3.2:3b`, and set OLLAMA_ENABLED=true.",
    },
}


class ProviderStatusRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def ensure_rows(self) -> list[ProviderStatus]:
        settings = get_settings()
        rows: list[ProviderStatus] = []
        created_any = False
        for key, meta in PROVIDER_DEFAULTS.items():
            row = self._session.get(ProviderStatus, key)
            if row is None:
                connected_default = (
                    is_tavily_configured()
                    if key == "tavily_search"
                    else (bool(settings.ollama_enabled) if key == "ollama_local" else True)
                )
                row = ProviderStatus(
                    provider_key=key,
                    display_name=meta["display_name"],
                    requires_api_key=meta["requires_api_key"],
                    connected=connected_default,
                    api_usage_note=meta["api_usage_note"],
                    fix_hint=meta["fix_hint"],
                )
                self._session.add(row)
                created_any = True
            rows.append(row)
        if created_any:
            self._session.commit()
        return rows

    def record_success(
        self,
        provider_key: str,
        *,
        records_retrieved: int = 0,
        http_status: int | None = 200,
    ) -> None:
        self.ensure_rows()
        row = self._session.get(ProviderStatus, provider_key)
        if row is None:
            return
        now = datetime.now(timezone.utc)
        row.connected = True
        row.last_success_at = now
        row.last_http_status = http_status
        row.requests_made_total = (row.requests_made_total or 0) + 1
        row.records_retrieved_total = (row.records_retrieved_total or 0) + max(0, records_retrieved)
        self._session.commit()

    def record_error(
        self,
        provider_key: str,
        *,
        error_message: str,
        http_status: int | None = None,
        connected: bool | None = None,
    ) -> None:
        self.ensure_rows()
        row = self._session.get(ProviderStatus, provider_key)
        if row is None:
            return
        now = datetime.now(timezone.utc)
        row.last_error_at = now
        row.last_error_message = error_message[:1000]
        row.last_http_status = http_status
        row.requests_made_total = (row.requests_made_total or 0) + 1
        if connected is not None:
            row.connected = connected
        self._session.commit()

    def list_statuses(self) -> list[dict[str, Any]]:
        rows = self.ensure_rows()
        settings = get_settings()
        tavily_ready = is_tavily_configured()
        out: list[dict[str, Any]] = []
        for r in rows:
            # Always reflect live key/config state for optional providers without exposing secrets!
            connected = r.connected
            api_note = r.api_usage_note
            if r.provider_key == "tavily_search":
                connected = tavily_ready
                api_note = (
                    f"Key configured in backend/.env (soft cap: {settings.tavily_daily_max_requests} req/day)."
                    if tavily_ready
                    else "Not configured — add optional TAVILY_API_KEY in backend/.env."
                )
            elif r.provider_key == "osm_overpass":
                api_note = f"Free community API (soft cap: {settings.overpass_daily_max_requests} req/day, {settings.overpass_cache_ttl_hours}h cache)."

            out.append(
                {
                    "provider_key": r.provider_key,
                    "display_name": r.display_name,
                    "requires_api_key": r.requires_api_key,
                    "connected": connected,
                    "last_success_at": r.last_success_at,
                    "last_error_at": r.last_error_at,
                    "last_error_message": r.last_error_message,
                    "last_http_status": r.last_http_status,
                    "records_retrieved_total": r.records_retrieved_total,
                    "requests_made_total": r.requests_made_total,
                    "api_usage_note": api_note,
                    "fix_hint": r.fix_hint,
                }
            )
        return out
