"""Who am I, simulated today, and the demo persona switcher."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import Capabilities, MeOut, PersonaOption, TodayOut, UserOut, ViewAsIn
from app.auth.deps import AuthContext, CurrentUser, RealAdmin, now_utc
from app.auth.persona import VIEW_AS_PERSONAS, clear_view_as_cookie, set_view_as_cookie, sign_view_as
from app.config import Settings, get_settings
from app.db.models import AuthIdentity, User
from app.db.session import get_session
from app.db.settings import get_expiring_window_days, get_today
from app.errors import Forbidden, UnprocessableRule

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


async def _me(ctx: AuthContext, session: AsyncSession, settings: Settings) -> MeOut:
    options: list[PersonaOption] = []
    if settings.demo_mode and ctx.real.role == "admin":
        rows = (await session.scalars(select(User).where(User.id.in_(VIEW_AS_PERSONAS)).order_by(User.id))).all()
        options = [PersonaOption(id=u.id, name=u.name, title=u.title, role=u.role) for u in rows]
    return MeOut(
        user=UserOut.model_validate(ctx.user),
        real_user=UserOut.model_validate(ctx.real),
        viewing_as=ctx.viewing_as,
        capabilities=_capabilities(ctx),
        demo_mode=settings.demo_mode,
        view_as_options=options,
    )


@router.get("/me", response_model=MeOut, summary="Current (effective) user")
async def get_me(ctx: CurrentUser, session: SessionDep, settings: SettingsDep) -> MeOut:
    async with session.begin():
        await session.execute(
            update(AuthIdentity).where(AuthIdentity.email == ctx.identity.email).values(last_login_at=now_utc())
        )
    return await _me(ctx, session, settings)


@router.get("/settings/today", response_model=TodayOut, summary="Simulated business date")
async def get_simulated_today(_: CurrentUser, session: SessionDep, settings: SettingsDep) -> TodayOut:
    return TodayOut(
        today=await get_today(session),
        expiring_window_days=await get_expiring_window_days(session),
        demo_mode=settings.demo_mode,
    )


@router.post("/session/view-as", response_model=MeOut, summary="Demo persona switcher (admin, DEMO_MODE only)")
async def view_as(
    body: ViewAsIn, ctx: RealAdmin, response: Response, session: SessionDep, settings: SettingsDep
) -> MeOut:
    if not settings.demo_mode:
        raise Forbidden("The persona switcher is only available in demo mode.")

    if body.persona_id is None or body.persona_id == ctx.real.id:
        clear_view_as_cookie(response, settings)
        return await _me(AuthContext(identity=ctx.identity, real=ctx.real, user=ctx.real), session, settings)

    if body.persona_id not in VIEW_AS_PERSONAS:
        raise UnprocessableRule(f"You can't view as '{body.persona_id}'.")
    persona = await session.get(User, body.persona_id)
    if persona is None:
        raise UnprocessableRule(f"User {body.persona_id} does not exist.")

    set_view_as_cookie(response, settings, sign_view_as(settings, ctx.real.id, persona.id))
    return await _me(AuthContext(identity=ctx.identity, real=ctx.real, user=persona), session, settings)
