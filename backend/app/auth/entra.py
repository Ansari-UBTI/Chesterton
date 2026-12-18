"""Microsoft Entra ID token validation (single tenant).

Two modes (`ENTRA_AUTH_MODE`):
- `id_token` (default): the SPA signs in with plain OpenID scopes (works with any app registration that has
  a Single-page application platform, no "Expose an API" needed) and sends its Microsoft-signed ID token.
  We check signature, `iss` (v2, our tenant), `aud` (= the SPA client id), `exp` and `tid`.
- `access_token`: the SPA requests `api://<id>/access_as_user`; we also check `scp`. Accepts v1 and v2 tokens.
Signing keys come from the tenant JWKS, cached by PyJWKClient.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from starlette.concurrency import run_in_threadpool

from app.config import Settings, get_settings
from app.errors import ServiceUnavailable, Unauthorized

ALGORITHMS = ["RS256"]


@dataclass(frozen=True)
class Identity:
    """Who signed in, as asserted by a validated token."""

    email: str
    name: str | None
    subject: str


@lru_cache
def _jwks_client(tenant_id: str) -> jwt.PyJWKClient:
    url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
    # cache_jwk_set + lifespan: the key set is refetched at most every hour (or on unknown kid).
    return jwt.PyJWKClient(url, cache_jwk_set=True, lifespan=3600, timeout=10)


def _valid_issuers(tenant_id: str) -> list[str]:
    return [
        f"https://login.microsoftonline.com/{tenant_id}/v2.0",  # v2 tokens
        f"https://sts.windows.net/{tenant_id}/",  # v1 tokens
    ]


def _valid_audiences(settings: Settings) -> list[str]:
    if settings.entra_auth_mode == "id_token":
        return [settings.spa_client_id]
    return sorted({settings.entra_api_client_id, f"api://{settings.entra_api_client_id}", settings.app_id_uri})


def _decode(token: str, settings: Settings) -> dict[str, Any]:
    try:
        signing_key = _jwks_client(settings.entra_tenant_id).get_signing_key_from_jwt(token)
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=ALGORITHMS,
            audience=_valid_audiences(settings),
            issuer=(
                _valid_issuers(settings.entra_tenant_id)[:1]  # ID tokens from the v2 endpoint use the v2 issuer
                if settings.entra_auth_mode == "id_token"
                else _valid_issuers(settings.entra_tenant_id)
            ),
            options={"require": ["exp", "iss", "aud"]},
            leeway=60,
        )
    except jwt.ExpiredSignatureError as e:
        raise Unauthorized("Your session has expired. Please sign in again.") from e
    except jwt.PyJWKClientConnectionError as e:
        raise ServiceUnavailable("Could not reach Microsoft to verify your sign-in.") from e
    except jwt.PyJWTError as e:
        raise Unauthorized("Invalid sign-in token.") from e
    return claims


def _require_scope(claims: dict[str, Any], scope: str) -> None:
    scopes = str(claims.get("scp", "")).split()
    if scope not in scopes:
        raise Unauthorized(f"Access token is missing the '{scope}' scope.")


def _email_from_claims(claims: dict[str, Any]) -> str:
    for key in ("email", "preferred_username", "upn", "unique_name"):
        value = claims.get(key)
        if isinstance(value, str) and "@" in value:
            return value.strip().lower()
    raise Unauthorized("Sign-in token has no email or UPN claim.")


async def validate_entra_token(token: str, settings: Settings | None = None) -> Identity:
    settings = settings or get_settings()
    if not settings.entra_configured:
        raise ServiceUnavailable("Microsoft sign-in is not configured (ENTRA_TENANT_ID / ENTRA_API_CLIENT_ID).")
    # PyJWKClient uses blocking urllib for the (cached) key fetch: keep it off the event loop.
    claims = await run_in_threadpool(_decode, token, settings)
    if claims.get("tid") and claims["tid"] != settings.entra_tenant_id:
        raise Unauthorized("Token was issued for a different tenant.")
    if settings.entra_auth_mode == "access_token":
        _require_scope(claims, settings.entra_api_scope)
    name = claims.get("name")
    return Identity(
        email=_email_from_claims(claims),
        name=name if isinstance(name, str) else None,
        subject=str(claims.get("oid") or claims.get("sub") or ""),
    )


TEST_TOKEN_PREFIX = "test:"


def identity_from_test_token(token: str) -> Identity:
    """`Bearer test:<email>`: dev/E2E only, guarded by `Settings.test_login_enabled`."""
    email = token[len(TEST_TOKEN_PREFIX) :].strip().lower()
    if "@" not in email:
        raise Unauthorized("Test token must look like 'test:<email>'.")
    return Identity(email=email, name=None, subject=f"test|{email}")
