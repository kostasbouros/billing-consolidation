from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All config comes from the environment (or a local .env that is never committed)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr = SecretStr("postgresql+asyncpg://portal:portal@127.0.0.1:5432/portal")
    db_connect_timeout_s: float = 5.0
    session_ttl_minutes: int = 480
    cookie_secure: bool = True
    log_level: str = "INFO"
    # Original uploads, stored read-only under their SHA-256. Holds personal data.
    upload_dir: Path = Path("uploads")


@lru_cache
def get_settings() -> Settings:
    return Settings()
