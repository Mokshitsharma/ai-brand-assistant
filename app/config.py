"""Application settings loaded from environment variables (and `.env` locally)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration. Every field maps to an upper-case env var of the same name."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    llm_timeout_seconds: float = 25.0
    database_url: str = "sqlite:///./brand_assistant.db"
    max_recent_messages: int = 12
    max_message_chars: int = 2000
    allowed_origins: str = "*"
    log_level: str = "INFO"

    @property
    def origins(self) -> list[str]:
        """CORS origins parsed from the comma-separated `ALLOWED_ORIGINS`."""
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
