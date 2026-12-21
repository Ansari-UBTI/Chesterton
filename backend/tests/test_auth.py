"""Entra token validation + persona cookie, without network (JWKS client is faked)."""

from __future__ import annotations

import time
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth import entra
from app.auth.persona import read_view_as, sign_view_as
from app.config import Settings
from app.errors import ServiceUnavailable, Unauthorized

TENANT = "11111111-2222-3333-4444-555555555555"
API_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeSigningKey:
    key = _KEY.public_key()


class _FakeJwks:
    def get_signing_key_from_jwt(self, _token: str) -> _FakeSigningKey:
        return _FakeSigningKey()


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setattr(entra, "_jwks_client", lambda _tenant: _FakeJwks())
    return Settings(
        _env_file=None,
        entra_tenant_id=TENANT,
        entra_api_client_id=API_ID,
        entra_auth_mode="access_token",
        session_secret="test-secret",
    )


def _token(**overrides: Any) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": f"https://login.microsoftonline.com/{TENANT}/v2.0",
        "aud": API_ID,
        "tid": TENANT,
        "iat": now,
        "nbf": now,
        "exp": now + 3600,
        "scp": "access_as_user",
        "preferred_username": "Priya.Raman@ShieldGeneral.demo",
        "name": "Priya Raman",
        "oid": "oid-1",
    }
    claims.update(overrides)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, _KEY, algorithm="RS256")


async def test_accepts_a_valid_v2_access_token_and_lowercases_the_email(settings: Settings) -> None:
    identity = await entra.validate_entra_token(_token(), settings)
    assert identity.email == "priya.raman@shieldgeneral.demo"
    assert identity.name == "Priya Raman"


async def test_accepts_a_v1_token_with_api_uri_audience(settings: Settings) -> None:
    token = _token(iss=f"https://sts.windows.net/{TENANT}/", aud=f"api://{API_ID}", upn="a@b.c")
    identity = await entra.validate_entra_token(token, settings)
    assert identity.email == "priya.raman@shieldgeneral.demo"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"aud": "some-other-api"}, "Invalid sign-in token"),
        ({"iss": "https://login.microsoftonline.com/other-tenant/v2.0"}, "Invalid sign-in token"),
        ({"exp": int(time.time()) - 3600}, "expired"),
        ({"scp": "User.Read"}, "access_as_user"),
        ({"preferred_username": None}, "no email"),
    ],
)
async def test_rejects_tokens_that_fail_a_check(settings: Settings, overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(Unauthorized, match=message):
        await entra.validate_entra_token(_token(**overrides), settings)


async def test_rejects_a_token_signed_with_another_key(settings: Settings) -> None:
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(jwt.decode(_token(), options={"verify_signature": False}), other, algorithm="RS256")
    with pytest.raises(Unauthorized):
        await entra.validate_entra_token(forged, settings)


async def test_reports_unconfigured_sign_in_clearly() -> None:
    with pytest.raises(ServiceUnavailable):
        await entra.validate_entra_token(_token(), Settings(_env_file=None))


def test_persona_cookie_only_works_for_the_admin_it_was_issued_to(settings: Settings) -> None:
    cookie = sign_view_as(settings, "U10", "U05")
    assert read_view_as(settings, cookie, "U10") == "U05"
    assert read_view_as(settings, cookie, "U11") is None
    assert read_view_as(settings, cookie + "tampered", "U10") is None


def test_persona_cookie_rejects_personas_outside_the_demo_list(settings: Settings) -> None:
    assert read_view_as(settings, sign_view_as(settings, "U10", "U08"), "U10") is None


def test_test_login_is_never_enabled_in_production() -> None:
    s = Settings(_env_file=None, e2e_test_mode=True, app_env="production")
    assert s.test_login_enabled is False


async def test_auth_config_exposes_only_public_ids(settings: Settings) -> None:
    from httpx import ASGITransport, AsyncClient

    from app.config import get_settings
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = (await client.get("/api/auth/config")).json()
    assert body == {
        "microsoft_enabled": True,
        "mode": "access_token",
        "tenant_id": TENANT,
        "client_id": API_ID,
        "api_scope": f"api://{API_ID}/access_as_user",
        "redirect_path": "/",
    }


async def test_auth_config_reports_sign_in_off_when_entra_is_not_set() -> None:
    from httpx import ASGITransport, AsyncClient

    from app.config import get_settings
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, session_secret="x")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = (await client.get("/api/auth/config")).json()
    assert body["microsoft_enabled"] is False
    assert body["client_id"] is None


async def test_accepts_a_custom_application_id_uri_as_audience(settings: Settings) -> None:
    settings.entra_app_id_uri = "api://chesterton-api"
    identity = await entra.validate_entra_token(_token(aud="api://chesterton-api"), settings)
    assert identity.email == "priya.raman@shieldgeneral.demo"


# ---------------------------------------------------------------- id_token mode (default)
def _id_token(**overrides: Any) -> str:
    """An ID token as Entra issues it to the SPA: aud = client id, v2 issuer, no scp."""
    return _token(scp=None, **overrides)


@pytest.fixture
def id_settings(settings: Settings) -> Settings:
    settings.entra_auth_mode = "id_token"
    return settings


async def test_id_token_mode_accepts_the_spa_id_token_without_a_scope(id_settings: Settings) -> None:
    identity = await entra.validate_entra_token(_id_token(), id_settings)
    assert identity.email == "priya.raman@shieldgeneral.demo"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "another-app-client-id"},
        {"aud": f"api://{API_ID}"},
        {"iss": f"https://sts.windows.net/{TENANT}/"},
        {"exp": int(time.time()) - 3600},
    ],
)
async def test_id_token_mode_rejects_tokens_for_other_apps_issuers_or_expired(
    id_settings: Settings, overrides: dict[str, Any]
) -> None:
    with pytest.raises(Unauthorized):
        await entra.validate_entra_token(_id_token(**overrides), id_settings)


async def test_default_mode_is_id_token_with_root_redirect() -> None:
    s = Settings(_env_file=None, session_secret="x")
    assert s.entra_auth_mode == "id_token"
    assert s.entra_redirect_path == "/"


async def test_auth_config_in_id_token_mode_sends_no_api_scope(id_settings: Settings) -> None:
    from httpx import ASGITransport, AsyncClient

    from app.config import get_settings
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_settings] = lambda: id_settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = (await client.get("/api/auth/config")).json()
    assert body["mode"] == "id_token"
    assert body["api_scope"] is None
    assert body["client_id"] == API_ID


# ---------------------------------------------------------------- admin: create a real person
@pytest.mark.parametrize("role", ["staff", "owner"])
async def test_admin_cannot_create_a_non_admin_person_for_their_own_email(role: str) -> None:
    from types import SimpleNamespace
    from typing import cast

    from app.api.admin import PersonIn, create_person
    from app.auth.deps import AuthContext
    from app.errors import UnprocessableRule

    me = entra.Identity(email="me@ubtiinc.com", name="Me", subject="s")
    ctx = cast(AuthContext, SimpleNamespace(identity=me))
    body = PersonIn(name="Me", email="Me@UBTIinc.com", title="Pricing Actuary", persona="pricing_actuary", role=role)
    with pytest.raises(UnprocessableRule, match="own admin access"):
        await create_person(body, ctx, cast(Any, None))
