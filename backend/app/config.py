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


class Settings(BaseSettings):
    # backend/.env only (real environment variables take precedence, e.g. on Azure).
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"

    # Database (Neon pooled connection string, sslmode=require)
    database_url: str = ""

    # Microsoft Entra ID (single tenant). The frontend gets the public IDs from GET /api/auth/config,
    # so nothing Entra-related lives in the frontend.
    # id_token (default): any app registration with a Single-page application platform works as is.
    # access_token: also needs "Expose an API" with the access_as_user scope (stricter, standard for APIs).
    entra_auth_mode: Literal["id_token", "access_token"] = "id_token"
    entra_redirect_path: str = "/"  # must match a SPA redirect URI on the app registration (origin + this path)
    entra_tenant_id: str = ""
    entra_api_client_id: str = ""
    entra_api_scope: str = "access_as_user"
    entra_spa_client_id: str = ""  # only if the SPA uses a separate app registration
    entra_app_id_uri: str = ""  # only if the Application ID URI is not api://<api client id>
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
    azure_openai_api_mode: Literal["v1", "classic"] = "v1"  # classic = AzureOpenAI client + AZURE_OPENAI_API_VERSION
    azure_openai_chat_deployment: str = ""
    azure_openai_embedding_deployment: str = ""

    # Upload limits
    max_upload_bytes: int = Field(default=5 * 1024 * 1024)

    # Apply the additive SQL migrations in app/db/migrations at startup
    auto_migrate: bool = True

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def spa_client_id(self) -> str:
        return self.entra_spa_client_id if _is_real(self.entra_spa_client_id) else self.entra_api_client_id

    @property
    def app_id_uri(self) -> str:
        if _is_real(self.entra_app_id_uri):
            return self.entra_app_id_uri.rstrip("/")
        return f"api://{self.entra_api_client_id}"

    @property
    def api_scope_uri(self) -> str:
        """Full delegated scope the SPA requests, e.g. api://<id>/access_as_user."""
        return f"{self.app_id_uri}/{self.entra_api_scope}"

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
