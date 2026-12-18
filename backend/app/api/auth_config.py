"""Public sign-in configuration for the SPA.

The frontend has no Entra settings of its own: it asks the backend which tenant, client ID and
scope to use. These are public identifiers (they appear in every sign-in URL), never secrets.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.schemas import AuthConfigOut
from app.config import Settings, get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfigOut, summary="Microsoft sign-in settings for the SPA (public)")
async def auth_config(settings: Annotated[Settings, Depends(get_settings)]) -> AuthConfigOut:
    if not settings.entra_configured:
        return AuthConfigOut(microsoft_enabled=False, tenant_id=None, client_id=None, api_scope=None)
    return AuthConfigOut(
        microsoft_enabled=True,
        tenant_id=settings.entra_tenant_id,
        client_id=settings.spa_client_id,
        api_scope=settings.api_scope_uri,
    )
