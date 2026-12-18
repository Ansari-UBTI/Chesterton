"""Backend settings. Secrets live only here (backend env), never in the frontend."""

from __future__ import annotations

import secrets
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    # Later files win: backend/.env overrides the repo-root .env.
    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"

    # Database (Neon pooled connection string, sslmode=require)
    database_url: str = ""

    # Microsoft Entra ID (single tenant). The SPA requests api://<api client id>/access_as_user.
    entra_tenant_id: str = ""
    entra_api_client_id: str = ""
    entra_api_scope: str = "access_as_user"
    admin_emails: str = ""

    # Demo + sessions
    demo_mode: bool = False
    e2e_test_mode: bool = False
    session_secret: str = ""
    cron_secret: str = ""
    cors_origins: str = "http://localhost:5173"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Azure OpenAI (deployment names come from env, never hard-coded)
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_api_version: str = ""
    azure_openai_chat_deployment: str = ""
    azure_openai_embedding_deployment: str = ""

    # Upload limits
    max_upload_bytes: int = Field(default=5 * 1024 * 1024)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def test_login_enabled(self) -> bool:
        """Dev/E2E bearer bypass (`Bearer test:<email>`). Never in production."""
        return self.e2e_test_mode and not self.is_production

    @property
    def entra_configured(self) -> bool:
        return _is_real(self.entra_tenant_id) and _is_real(self.entra_api_client_id)

    @property
    def ai_configured(self) -> bool:
        return all(
            _is_real(v)
            for v in (
                self.azure_openai_endpoint,
                self.azure_openai_api_key,
                self.azure_openai_chat_deployment,
            )
        )


def _is_real(value: str) -> bool:
    """Treat empty strings and `<placeholder>` values from .env.example as unset."""
    return bool(value) and "<" not in value


_dev_secret = secrets.token_urlsafe(32)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.session_secret:
        if s.is_production:
            raise RuntimeError("SESSION_SECRET must be set in production")
        warnings.warn(
            "SESSION_SECRET not set; using a per-process secret (persona cookie resets on restart)",
            stacklevel=1,
        )
        s.session_secret = _dev_secret
    return s
