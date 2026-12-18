"""Demo persona switcher ("View as"): a signed, httpOnly cookie.

Honoured only when DEMO_MODE=true AND the real (token) user is an admin AND the cookie was issued
to that same real user. Otherwise it is ignored.
"""

from __future__ import annotations

from fastapi import Response
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.config import Settings

COOKIE_NAME = "chesterton_view_as"
MAX_AGE_SECONDS = 12 * 60 * 60
_SALT = "chesterton.view-as.v1"

# The personas the demo switcher offers (chesterton-domain skill).
VIEW_AS_PERSONAS: tuple[str, ...] = ("U01", "U03", "U04", "U05", "U06", "U07")


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt=_SALT)


def sign_view_as(settings: Settings, real_user_id: str, persona_id: str) -> str:
    return _serializer(settings).dumps({"real": real_user_id, "as": persona_id})


def read_view_as(settings: Settings, cookie: str | None, real_user_id: str) -> str | None:
    if not cookie:
        return None
    try:
        data = _serializer(settings).loads(cookie, max_age=MAX_AGE_SECONDS)
    except BadSignature:
        return None
    if not isinstance(data, dict) or data.get("real") != real_user_id:
        return None
    persona = data.get("as")
    return persona if isinstance(persona, str) and persona in VIEW_AS_PERSONAS else None


def set_view_as_cookie(response: Response, settings: Settings, value: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        value,
        max_age=MAX_AGE_SECONDS,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/api",
    )


def clear_view_as_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/api",
    )
