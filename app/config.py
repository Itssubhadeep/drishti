"""Application settings, loaded from environment variables or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.2.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="DRISHTI_", extra="ignore")

    pseudonym_key: str = "dev-only-insecure-key"
    database_url: str = "sqlite:///./drishti.db"
    youtube_api_key: str = ""
    bluesky_handle: str = ""
    bluesky_app_password: str = ""
    telegram_api_id: str = ""
    telegram_api_hash: str = ""
    telegram_session: str = "drishti_telegram"
    telegram_channels: str = ""          # comma separated public channel usernames
    evidence_dir: str = "evidence_store"
    max_upload_mb: int = 10
    max_results_per_source: int = 50
    http_timeout_seconds: float = 20.0

    @property
    def using_insecure_key(self) -> bool:
        return self.pseudonym_key in ("", "dev-only-insecure-key", "change-me-to-a-long-random-value")


@lru_cache
def get_settings() -> Settings:
    return Settings()
