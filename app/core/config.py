"""Centralized configuration loaded from environment variables via pydantic-settings."""

import secrets
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings with safe defaults for local development and deployment."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PlacementPilot"
    ENVIRONMENT: str = "development"
    APP_URL: str = "http://localhost:3000"
    DATABASE_URL: str = "sqlite:///./placement_pilot.db"
    SECRET_KEY: str = ""
    GEMINI_API_KEY: str = ""
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000"

    SESSION_COOKIE_NAME: str = "pp_session"
    CSRF_COOKIE_NAME: str = "pp_csrf"
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 7  # 7 days

    MAX_LOGIN_ATTEMPTS: int = 5
    LOCKOUT_SECONDS: int = 300  # 5 minutes
    MAX_RESUME_BYTES: int = 100_000  # 100 KB upload cap
    MAX_RESUME_CHARS: int = 30_000
    ANALYTICS_CACHE_TTL_SECONDS: int = 45
    STATIC_VERSION: str = "20261208"

    @field_validator("SECRET_KEY", mode="before")
    @classmethod
    def ensure_secret_key(cls, value: str | None) -> str:
        """Generate an ephemeral random secret in memory if none is configured."""
        cleaned = (value or "").strip()
        if not cleaned:
            return secrets.token_urlsafe(32)
        return cleaned

    @field_validator("GEMINI_API_KEY", mode="before")
    @classmethod
    def sanitize_gemini_key(cls, value: str | None) -> str:
        """Treat template placeholder values as unconfigured."""
        cleaned = (value or "").strip()
        if cleaned in {"", "MY_GEMINI_API_KEY"}:
            return ""
        return cleaned

    @property
    def cors_origins(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        origins = [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]
        if self.APP_URL and self.APP_URL not in origins and self.APP_URL != "MY_APP_URL":
            origins.append(self.APP_URL)
        return origins

    @property
    def has_gemini_key(self) -> bool:
        """Return True when a live Gemini API key is configured."""
        return bool(self.GEMINI_API_KEY)


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
