"""Asynchronous, loopback-only HTTP client for local Ollama inference (Phase 9).

Privacy & safety guardrails:
- Accepts ONLY local loopback URLs (127.0.0.1, localhost, ::1) so company data never leaves the machine.
- Never requires an API key.
- Enforces strict prompt/response character caps and HTTP request timeouts.
- Never blocks the FastAPI event loop (uses httpx.AsyncClient).
- Never downloads or loads large models automatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import Settings, get_settings

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

SETUP_HINT = (
    "Ollama is optional. To enable local AI on Windows: install Ollama from https://ollama.com/download, "
    "run `ollama pull llama3.2:3b` (lightweight ~2 GB), ensure `ollama serve` is running locally, "
    "and set OLLAMA_ENABLED=true in backend/.env."
)


class OllamaError(Exception):
    """Safe user-facing error raised when local Ollama inference cannot complete."""

    def __init__(self, message: str, *, code: str = "ollama_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class InstalledModel:
    name: str
    size_gb: float | None = None
    modified_at: str | None = None


@dataclass(frozen=True)
class OllamaStatus:
    ollama_running: bool
    configured_enabled: bool
    base_url: str
    default_model: str
    selected_model: str
    model_available: bool
    available_models: list[InstalledModel] = field(default_factory=list)
    error_message: str | None = None
    setup_hint: str = SETUP_HINT


@dataclass(frozen=True)
class OllamaGenerationResult:
    text: str
    model: str
    duration_ms: int


def validate_loopback_base_url(base_url: str) -> str:
    """Strictly reject non-loopback Ollama endpoints so private lead data stays local."""
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme.lower() not in {"http", "https"} or host not in _LOOPBACK_HOSTS:
        raise OllamaError(
            "OLLAMA_BASE_URL must point to a local loopback host (http://127.0.0.1:11434 or http://localhost:11434) "
            "to keep all business data strictly local.",
            code="non_loopback_blocked",
        )
    return cleaned


class OllamaClient:
    """Thin async wrapper around Ollama's local HTTP API (/api/tags and /api/generate)."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    def _safe_base_url(self) -> str:
        return validate_loopback_base_url(self._settings.ollama_base_url)

    def _make_client(self, timeout_seconds: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=3.0),
            transport=self._transport,
            follow_redirects=False,
        )

    async def list_models(self) -> list[InstalledModel]:
        base_url = self._safe_base_url()
        try:
            async with self._make_client(min(6.0, self._settings.ollama_timeout)) as client:
                resp = await client.get(f"{base_url}/api/tags")
        except httpx.TimeoutException as exc:
            raise OllamaError("Timed out connecting to local Ollama server.", code="timeout") from exc
        except httpx.RequestError as exc:
            raise OllamaError(
                "Local Ollama server is not reachable. Install/start Ollama or continue using deterministic fallback.",
                code="connection_error",
            ) from exc

        if resp.status_code != 200:
            raise OllamaError(
                f"Ollama /api/tags returned HTTP {resp.status_code}.",
                code="http_error",
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise OllamaError("Ollama returned invalid JSON for model list.", code="invalid_response") from exc

        raw_models = data.get("models") if isinstance(data, dict) else None
        if not isinstance(raw_models, list):
            return []

        models: list[InstalledModel] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or entry.get("model") or "").strip()
            if not name:
                continue
            size_bytes = entry.get("size")
            size_gb = round(float(size_bytes) / (1024**3), 2) if isinstance(size_bytes, (int, float)) else None
            modified_at = str(entry.get("modified_at")) if entry.get("modified_at") else None
            models.append(InstalledModel(name=name, size_gb=size_gb, modified_at=modified_at))
        return models

    async def check_status(self, selected_model: str | None = None) -> OllamaStatus:
        target_model = (selected_model or self._settings.ollama_model).strip()
        try:
            base_url = self._safe_base_url()
        except OllamaError as exc:
            return OllamaStatus(
                ollama_running=False,
                configured_enabled=self._settings.ollama_enabled,
                base_url=self._settings.ollama_base_url,
                default_model=self._settings.ollama_model,
                selected_model=target_model,
                model_available=False,
                available_models=[],
                error_message=str(exc),
            )

        try:
            models = await self.list_models()
        except OllamaError as exc:
            return OllamaStatus(
                ollama_running=False,
                configured_enabled=self._settings.ollama_enabled,
                base_url=base_url,
                default_model=self._settings.ollama_model,
                selected_model=target_model,
                model_available=False,
                available_models=[],
                error_message=str(exc),
            )

        names = {m.name for m in models}
        # Allow matching tagless default (e.g. "llama3.2" matching "llama3.2:latest") strictly against installed models.
        model_available = target_model in names or any(
            n.split(":", maxsplit=1)[0] == target_model for n in names
        )
        err = None
        if not model_available:
            err = (
                f"Model '{target_model}' is not installed locally. "
                f"Run `ollama pull {target_model}` or choose an installed model."
            )
        return OllamaStatus(
            ollama_running=True,
            configured_enabled=self._settings.ollama_enabled,
            base_url=base_url,
            default_model=self._settings.ollama_model,
            selected_model=target_model,
            model_available=model_available,
            available_models=models,
            error_message=err,
        )

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
    ) -> OllamaGenerationResult:
        """Send a bounded, local-only prompt to Ollama /api/generate (no auto model pulls)."""
        base_url = self._safe_base_url()
        target_model = (model or self._settings.ollama_model).strip()
        if not target_model:
            raise OllamaError("No Ollama model specified.", code="missing_model")

        status = await self.check_status(target_model)
        if not status.ollama_running:
            raise OllamaError(
                status.error_message or "Local Ollama server is not running.",
                code="connection_error",
            )
        if not status.model_available:
            raise OllamaError(
                status.error_message or f"Model '{target_model}' is not installed.",
                code="missing_model",
            )

        max_prompt = self._settings.ollama_max_prompt_chars
        max_response = self._settings.ollama_max_response_chars
        safe_prompt = prompt.strip()[:max_prompt]
        payload: dict[str, Any] = {
            "model": target_model,
            "prompt": safe_prompt,
            "stream": False,
            "options": {"temperature": 0.3, "num_predict": 900},
        }
        if system:
            payload["system"] = system.strip()[:2000]

        start = time.perf_counter()
        try:
            async with self._make_client(self._settings.ollama_timeout) as client:
                resp = await client.post(f"{base_url}/api/generate", json=payload)
        except httpx.TimeoutException as exc:
            raise OllamaError(
                f"Local Ollama generation timed out after {self._settings.ollama_timeout:.0f}s.",
                code="timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise OllamaError(
                "Connection to local Ollama server failed during generation.",
                code="connection_error",
            ) from exc

        if resp.status_code == 404:
            raise OllamaError(
                f"Model '{target_model}' was not found in Ollama.",
                code="missing_model",
            )
        if resp.status_code != 200:
            raise OllamaError(
                f"Ollama generation failed with HTTP {resp.status_code}.",
                code="http_error",
            )

        try:
            data = resp.json()
        except ValueError as exc:
            raise OllamaError("Ollama returned invalid JSON response.", code="invalid_response") from exc

        text = str(data.get("response") or "").strip() if isinstance(data, dict) else ""
        if not text:
            raise OllamaError("Ollama returned an empty response.", code="empty_response")

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return OllamaGenerationResult(
            text=text[:max_response],
            model=target_model,
            duration_ms=elapsed_ms,
        )
