"""Who am I, and the simulated business date."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import Capabilities, MeOut, TodayOut, UserOut
from app.auth.deps import AuthContext, CurrentUser, now_utc
from app.config import Settings, get_settings
from app.db.models import AuthIdentity
from app.db.session import get_session
from app.db.settings import get_expiring_window_days, get_today

router = APIRouter(prefix="/api", tags=["me"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _capabilities(ctx: AuthContext) -> Capabilities:
    u = ctx.user
    return Capabilities(
        decide_own_rules=u.role in ("owner", "admin"),
        import_rules=u.role in ("owner", "admin"),
        manage_orphans_and_escalations=u.role == "admin" or (u.role == "owner" and ctx.is_chief_actuary),
        admin=u.role == "admin",
    )


def _me(ctx: AuthContext, settings: Settings) -> MeOut:
    return MeOut(user=UserOut.model_validate(ctx.user), capabilities=_capabilities(ctx), demo_mode=settings.demo_mode)


@router.get("/me", response_model=MeOut, summary="Current (effective) user")
async def get_me(ctx: CurrentUser, session: SessionDep, settings: SettingsDep) -> MeOut:
    async with session.begin():
        await session.execute(
            update(AuthIdentity).where(AuthIdentity.email == ctx.identity.email).values(last_login_at=now_utc())
        )
    return _me(ctx, settings)


@router.get("/settings/today", response_model=TodayOut, summary="Simulated business date")
async def get_simulated_today(_: CurrentUser, session: SessionDep, settings: SettingsDep) -> TodayOut:
    return TodayOut(
        today=await get_today(session),
        expiring_window_days=await get_expiring_window_days(session),
        demo_mode=settings.demo_mode,
    )
