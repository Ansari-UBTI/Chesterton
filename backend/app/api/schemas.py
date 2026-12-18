"""Shared Pydantic response/request models (exported to the frontend via OpenAPI)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RoleName = Literal["staff", "owner", "admin"]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: str
    persona: str
    role: RoleName
    title: str
    status: Literal["active", "left"]


class Capabilities(BaseModel):
    """What the effective user may do. UI hint only: the server re-checks on every request."""

    decide_own_rules: bool
    import_rules: bool
    manage_orphans_and_escalations: bool
    admin: bool


class PersonaOption(BaseModel):
    id: str
    name: str
    title: str
    role: RoleName


class MeOut(BaseModel):
    user: UserOut
    real_user: UserOut
    viewing_as: bool
    capabilities: Capabilities
    demo_mode: bool
    view_as_options: list[PersonaOption] = Field(
        description="Personas the real user may switch to (admins in demo mode only)."
    )


class TodayOut(BaseModel):
    today: date
    expiring_window_days: int
    demo_mode: bool


class ViewAsIn(BaseModel):
    persona_id: str | None = Field(default=None, description="User id to view as, or null to stop.")


class AuthConfigOut(BaseModel):
    """Public sign-in settings for the SPA (IDs only, no secrets)."""

    microsoft_enabled: bool
    mode: Literal["id_token", "access_token"]
    tenant_id: str | None
    client_id: str | None
    api_scope: str | None = Field(description="Only in access_token mode.")
    redirect_path: str


class HealthOut(BaseModel):
    status: Literal["ok"]
    database: Literal["ok", "unseeded", "unconfigured", "error"]
    ai: Literal["configured", "unconfigured"]
    auth: Literal["entra", "entra+test", "test", "unconfigured"]
