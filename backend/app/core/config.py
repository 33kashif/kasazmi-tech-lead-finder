"""Environment-driven application settings using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Validated backend configuration loaded from environment or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(
        default="KASAZMI TECH Lead Finder & Opportunity Radar",
        description="Human-readable application title.",
    )
    app_version: str = Field(default="1.0.0", description="Current semantic version.")
    app_env: Literal["development", "testing", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    enable_api_docs: bool = True

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    data_mode: Literal["mock", "live"] = "mock"
    database_url: str = "sqlite:///./data/kasazmi.db"
    sql_echo: bool = False

    # Phase 9: Optional local Ollama AI (loopback-only; works 100% when disabled/absent).
    ollama_enabled: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout: float = Field(
        default=60.0,
        ge=5.0,
        le=300.0,
        validation_alias=AliasChoices("OLLAMA_TIMEOUT", "OLLAMA_TIMEOUT_SECONDS"),
    )
    ollama_max_prompt_chars: int = Field(default=8000, ge=500, le=20000)
    ollama_max_response_chars: int = Field(default=6000, ge=500, le=20000)

    # Phase 4: Free OpenStreetMap / Overpass API settings (strictly backend-only).
    overpass_api_url: str = "https://overpass-api.de/api/interpreter"
    osm_user_agent: str = (
        "KASAZMI-TECH-Lead-Finder/0.4 (local zero-budget research tool; ODbL)"
    )
    overpass_timeout_seconds: float = Field(default=30.0, ge=5.0, le=90.0)
    overpass_min_interval_seconds: float = Field(default=5.0, ge=0.0, le=120.0)
    overpass_cache_ttl_hours: int = Field(default=168, ge=1, le=720)
    overpass_daily_max_requests: int = Field(default=60, ge=1, le=500)

    # Optional Tavily Search API (strictly backend-only; free tier optional, NO billing auto-enabled).
    tavily_api_key: str | None = Field(default=None, description="Optional Tavily API key.")
    tavily_base_url: str = "https://api.tavily.com/search"
    tavily_timeout_seconds: float = Field(default=20.0, ge=5.0, le=60.0)
    tavily_daily_max_requests: int = Field(default=25, ge=1, le=200)

    # Phase 5: SSRF-safe website auditing settings (zero paid APIs).
    audit_user_agent: str = (
        "KASAZMI-TECH-Website-Auditor/0.5 (+local research tool; respects robots.txt)"
    )
    audit_timeout_seconds: float = Field(default=12.0, ge=3.0, le=30.0)
    audit_max_response_bytes: int = Field(default=2_000_000, ge=50_000, le=10_000_000)
    audit_max_redirects: int = Field(default=5, ge=0, le=10)
    audit_max_internal_links: int = Field(default=8, ge=0, le=20)
    audit_enable_playwright: bool = False
    audit_enable_lighthouse: bool = True

    # Phase 6: Free public hiring & announcement discovery settings.
    opportunities_user_agent: str = (
        "KASAZMI-TECH-Opportunity-Discovery/0.6 (+local zero-budget research tool)"
    )
    opportunities_timeout_seconds: float = Field(default=15.0, ge=3.0, le=45.0)
    opportunities_cache_ttl_hours: int = Field(default=6, ge=1, le=72)
    opportunities_min_interval_seconds: float = Field(default=3.0, ge=0.0, le=60.0)
    opportunities_daily_max_requests: int = Field(default=120, ge=1, le=500)
    opportunities_max_age_days: int = Field(default=45, ge=7, le=180)

    # Phase 7: Public business contact intelligence settings.
    contacts_user_agent: str = (
        "KASAZMI-TECH-Contact-Intel/0.7 (+local research tool; respects robots.txt)"
    )
    contacts_timeout_seconds: float = Field(default=12.0, ge=3.0, le=30.0)
    contacts_cache_ttl_hours: int = Field(default=168, ge=1, le=720)
    contacts_min_interval_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    contacts_daily_max_requests: int = Field(default=150, ge=1, le=500)
    contacts_max_pages: int = Field(default=3, ge=1, le=5)

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS must include at least one allowed origin.")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        if self.app_env == "production" and "*" in self.cors_origins_list:
            raise ValueError("Wildcard CORS_ORIGINS='*' is forbidden when APP_ENV=production.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parsed list of allowed browser origins for FastAPI CORS middleware."""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative SQLite file paths against backend/ so CWD never splits DB files."""
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            raw_path = self.database_url[len(prefix) :]
            if raw_path and raw_path != ":memory:":
                path_obj = Path(raw_path)
                if not path_obj.is_absolute():
                    resolved = (BACKEND_DIR / path_obj).resolve()
                    return f"{prefix}{resolved.as_posix()}"
        return self.database_url

    @property
    def database_engine_label(self) -> str:
        """Safe database backend name without exposing credentials or file paths."""
        scheme = self.database_url.split(":", maxsplit=1)[0].lower()
        if "sqlite" in scheme:
            return "sqlite"
        if "postgres" in scheme:
            return "postgresql"
        return scheme or "unconfigured"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance so config is parsed once per process."""
    return Settings()
