"""Application settings, loaded from environment variables or a .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.3.1"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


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
    telegram_channels_file: str = "config/telegram_channels.json"
    rss_feeds_file: str = "config/rss_feeds.json"
    google_factcheck_api_key: str = ""   # empty = reuse youtube_api_key (same Google project)
    factcheck_channels: str = "PIB_FactCheck"   # Telegram channels treated as fact-check sources
    abuse_model_path: str = "models/abuse_model.joblib"
    flag_threshold: float = 20.0         # posts scoring below this are not queued
    evidence_dir: str = "evidence_store"
    max_upload_mb: int = 10
    max_results_per_source: int = 50
    http_timeout_seconds: float = 20.0

    def project_path(self, value: str) -> Path:
        """Relative paths in settings are relative to the project folder, not the current directory."""
        p = Path(value)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def using_insecure_key(self) -> bool:
        return self.pseudonym_key in ("", "dev-only-insecure-key", "change-me-to-a-long-random-value")


@lru_cache
def get_settings() -> Settings:
    return Settings()
