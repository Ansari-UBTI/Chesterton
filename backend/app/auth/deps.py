"""FastAPI auth dependencies.

`get_current_user` is the single entry point every router uses:
bearer token → identity → `auth_identities` → real user → (persona cookie) → effective user.
Permission checks always run against the *effective* user.

Note: it commits its own (short) transaction before returning, so route handlers can open
`async with session.begin():` for their writes.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.entra import TEST_TOKEN_PREFIX, Identity, identity_from_test_token, validate_entra_token
from app.auth.persona import COOKIE_NAME, read_view_as
from app.config import Settings, get_settings
from app.db.models import AuthIdentity, User
from app.db.session import get_session
from app.errors import Forbidden, ServiceUnavailable, Unauthorized

ADMIN_USER_ID = "U10"
CHIEF_ACTUARY_PERSONA = "chief_actuary"
Role = str  # 'staff' | 'owner' | 'admin'


@dataclass(frozen=True)
class AuthContext:
    identity: Identity
    real: User
    user: User  # effective user (persona when viewing-as, else real)

    @property
    def viewing_as(self) -> bool:
        return self.real.id != self.user.id

    @property
    def is_admin(self) -> bool:
        return self.user.role == "admin"

    @property
    def is_chief_actuary(self) -> bool:
        return self.user.persona == CHIEF_ACTUARY_PERSONA


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("Sign in with Microsoft to continue.")
    return token.strip()


async def get_identity(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> Identity:
    token = _bearer(request)
    if token.startswith(TEST_TOKEN_PREFIX):
        if not settings.test_login_enabled:
            raise Unauthorized("Test sign-in is disabled.")
        return identity_from_test_token(token)
    return await validate_entra_token(token, settings)


async def _next_user_id(session: AsyncSession) -> str:
    ids = (await session.scalars(select(User.id))).all()
    numbers = [int(m.group(1)) for i in ids if (m := re.fullmatch(r"U(\d+)", i))]
    return f"U{(max(numbers, default=0) + 1):02d}"


async def resolve_real_user(session: AsyncSession, identity: Identity, settings: Settings) -> User:
    """Look up (or provision) the user row for a signed-in identity."""
    mapping = await session.get(AuthIdentity, identity.email)
    if mapping is not None:
        user = await session.get(User, mapping.user_id)
        if user is not None:
            return user

    # First sign-in for this email.
    if identity.email in settings.admin_email_set:
        if await session.get(User, ADMIN_USER_ID) is None:
            raise ServiceUnavailable(
                "The database has no Chesterton seed data (user U10 is missing). "
                "Run `uv run python -m app.scripts.seed` in backend/ or db/chesterton_neon.sql in Neon.",
                title="Database not seeded",
            )
        user_id = ADMIN_USER_ID
    else:
        existing = await session.scalar(select(User).where(func.lower(User.email) == identity.email))
        if existing is not None:
            user_id = existing.id
        else:
            user_id = await _next_user_id(session)
            local = identity.email.split("@", 1)[0]
            session.add(
                User(
                    id=user_id,
                    name=identity.name or local.replace(".", " ").title(),
                    email=identity.email,
                    persona="underwriter",
                    role="staff",
                    title="Underwriter, Commercial Fire",
                    status="active",
                    is_seed=False,
                )
            )
            await session.flush()

    await session.execute(
        pg_insert(AuthIdentity)
        .values(email=identity.email, user_id=user_id, display_name=identity.name)
        .on_conflict_do_nothing(index_elements=[AuthIdentity.email])
    )
    mapping = await session.get(AuthIdentity, identity.email, populate_existing=True)
    user = await session.get(User, mapping.user_id if mapping else user_id)
    if user is None:  # pragma: no cover - FK guarantees this
        raise Unauthorized("Your account could not be resolved.")
    return user


async def get_current_user(
    request: Request,
    identity: Annotated[Identity, Depends(get_identity)],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    real = await resolve_real_user(session, identity, settings)
    effective = real
    if settings.demo_mode and real.role == "admin":
        persona_id = read_view_as(settings, request.cookies.get(COOKIE_NAME), real.id)
        if persona_id:
            persona = await session.get(User, persona_id)
            if persona is not None:
                effective = persona
    await session.commit()
    request.state.user_id = effective.id
    return AuthContext(identity=identity, real=real, user=effective)


CurrentUser = Annotated[AuthContext, Depends(get_current_user)]


def require_role(*roles: Role) -> Callable[[AuthContext], Awaitable[AuthContext]]:
    """Dependency factory: effective user must have one of `roles` (admin always passes)."""

    async def _guard(ctx: CurrentUser) -> AuthContext:
        if ctx.user.role == "admin" or ctx.user.role in roles:
            return ctx
        raise Forbidden(f"This needs the {' or '.join(roles)} role.")

    return _guard


async def require_admin(ctx: CurrentUser) -> AuthContext:
    if not ctx.is_admin:
        raise Forbidden("Only platform admins can do this.")
    return ctx


async def require_real_admin(ctx: CurrentUser) -> AuthContext:
    """For actions that must not be reachable via a persona (e.g. switching persona itself)."""
    if ctx.real.role != "admin":
        raise Forbidden("Only platform admins can do this.")
    return ctx


OwnerOrAdmin = Annotated[AuthContext, Depends(require_role("owner"))]
AdminUser = Annotated[AuthContext, Depends(require_admin)]
RealAdmin = Annotated[AuthContext, Depends(require_real_admin)]


def now_utc() -> datetime:
    """Wall-clock time for audit timestamps only (never business logic)."""
    return datetime.now(UTC)
