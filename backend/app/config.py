from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All config comes from the environment (or a local .env that is never committed)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr = SecretStr("postgresql+asyncpg://portal:portal@127.0.0.1:5432/portal")
    db_connect_timeout_s: float = 5.0
    # The role the app switches to on connect (migration 0009 makes portal_app); unset = none.
    database_role: str | None = None
    cookie_secure: bool = True
    log_level: str = "INFO"
    # Original uploads, stored read-only under their SHA-256. Holds personal data.
    upload_dir: Path = Path("uploads")
    # Where people open the site; set-password links are built on it.
    public_base_url: str = "http://localhost:5173"
    # Fernet key for the stored TOTP secrets: `python -c "from cryptography.fernet import Fernet;
    # print(Fernet.generate_key().decode())"`. Never committed; without it enrolment is refused.
    totp_encryption_key: SecretStr | None = None
    totp_issuer: str = "Billing Consolidation Portal"
    # Shared folder the worker imports from every few minutes (app.folder_import); unset = off.
    import_watch_dir: Path | None = None
    # The dashboard builder: widgets made from approved measures (ADR 0012). Off until its speed
    # is proven on full-size months.
    dashboard_builder: bool = False
    # Monthly AI summary (app.ai_providers): "anthropic", or unset = off. The provider reads its
    # own credentials from the environment (ANTHROPIC_API_KEY).
    ai_summary_provider: str | None = None
    ai_summary_model: str = "claude-opus-5-5"
    ai_summary_timeout_s: float = 120.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
