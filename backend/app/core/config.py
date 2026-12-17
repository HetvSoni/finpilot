"""Application settings, loaded from environment variables / .env files.

Nothing secret is hardcoded. If JWT_SECRET is not provided, a random secret is
generated once and stored in ``backend/.jwt_secret`` (git-ignored) so sessions
survive server restarts on the local demo machine.
"""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "FinPilot API"
    environment: str = "local-demo"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'finpilot.db').as_posix()}"

    jwt_secret: str | None = None
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    session_cookie_name: str = "finpilot_session"
    cookie_secure: bool = False  # local demo runs on http://localhost

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    auth_rate_limit_per_minute: int = 10
    assistant_rate_limit_per_minute: int = 40

    seed_demo_on_startup: bool = True
    demo_email: str = "demo@example.com"
    demo_password: str = "FinPilot@Demo1"
    # Local administrator for the Admin page (database overview + exports). Change it in .env.
    admin_email: str = "admin@example.com"
    admin_password: str = "FinPilot@Admin1"

    # Optional Plaid integration — SANDBOX ONLY (fake institutions and test logins, free developer keys).
    # Leave empty to hide the "Connect with Plaid" button; the app works fully without it.
    plaid_client_id: str | None = None
    plaid_secret: str | None = None
    plaid_env: str = "sandbox"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_jwt_secret() -> str:
    settings = get_settings()
    if settings.jwt_secret:
        return settings.jwt_secret
    secret_file = BACKEND_DIR / ".jwt_secret"
    if secret_file.exists():
        value = secret_file.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = secrets.token_urlsafe(64)
    secret_file.write_text(value, encoding="utf-8")
    return value
