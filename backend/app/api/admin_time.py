"""Time Machine, Reset demo (admin) and the daily lapse sweep (cron)."""

from __future__ import annotations

import hmac
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import AdminUser
from app.config import Settings, get_settings
from app.db.models import Rule
from app.db.session import get_session
from app.db.settings import get_today
from app.domain.dates import fmt_date
from app.errors import Unauthorized
from app.format import format_inr
from app.services.lifecycle import advance_time, reset_demo, sweep_and_store

router = APIRouter(prefix="/api", tags=["time machine"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class TimeMachineIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=366)
    to: date | None = None

    @model_validator(mode="after")
    def _one(self) -> TimeMachineIn:
        if (self.days is None) == (self.to is None):
            raise ValueError("Give either days or a target date.")
        return self


class StatusChangeOut(BaseModel):
    rule_id: str
    title: str
    before: str
    after: Literal["lapsed", "escalated"]
    message: str
    overcharge_removed: float
    hours_saved: float


class TimeMachineOut(BaseModel):
    from_date: date
    to_date: date
    changes: list[StatusChangeOut]
    notifications_sent: int
    hours_saved_before: float
    hours_saved_after: float
    overcharge_removed_before: float
    overcharge_removed_after: float


class ResetOut(BaseModel):
    today: date
    notifications_sent: int


class SweepOut(BaseModel):
    today: date
    changes: list[str]
    notifications_sent: int


@router.post(
    "/admin/time-machine", response_model=TimeMachineOut, summary="Advance the simulated date and run the sweep"
)
async def time_machine(body: TimeMachineIn, ctx: AdminUser, session: SessionDep) -> TimeMachineOut:
    async with session.begin():
        travel = await advance_time(session, ctx.user.id, days=body.days, to=body.to)
        titles = {c.rule_id: (await session.get(Rule, c.rule_id)) for c in travel.result.changes}
    changes: list[StatusChangeOut] = []
    for c in travel.result.changes:
        hours, overcharge = travel.savings_after.by_rule.get(c.rule_id, (0.0, 0.0))
        row = titles[c.rule_id]
        if c.after == "lapsed":
            extra = f" {format_inr(overcharge)}/yr overcharge removed." if overcharge else ""
            message = f"{c.rule_id} has lapsed: nobody stood behind it.{extra}"
        else:
            message = f"{c.rule_id} is critical: escalated to the Chief Actuary and still enforced."
        changes.append(
            StatusChangeOut(
                rule_id=c.rule_id,
                title=row.title if row else c.rule_id,
                before=c.before,
                after=c.after,
                message=message,
                overcharge_removed=round(overcharge, 2),
                hours_saved=round(hours, 1),
            )
        )
    return TimeMachineOut(
        from_date=travel.from_date,
        to_date=travel.to_date,
        changes=changes,
        notifications_sent=len(travel.result.notifications),
        hours_saved_before=travel.savings_before.hours_saved,
        hours_saved_after=travel.savings_after.hours_saved,
        overcharge_removed_before=travel.savings_before.overcharge_removed_per_year,
        overcharge_removed_after=travel.savings_after.overcharge_removed_per_year,
    )


@router.post("/admin/reset-demo", response_model=ResetOut, summary="Restore the seeded demo (chesterton_reset_demo)")
async def post_reset(_: AdminUser, session: SessionDep) -> ResetOut:
    async with session.begin():
        today, result = await reset_demo(session)
    return ResetOut(today=today, notifications_sent=len(result.notifications))


@router.post("/cron/lapse-sweep", response_model=SweepOut, summary="Daily sweep (Bearer CRON_SECRET)")
async def cron_sweep(request: Request, session: SessionDep, settings: SettingsDep) -> SweepOut:
    header = request.headers.get("authorization", "")
    expected = f"Bearer {settings.cron_secret}"
    if not settings.cron_secret or "<" in settings.cron_secret or not hmac.compare_digest(header, expected):
        raise Unauthorized("Invalid cron secret.")
    async with session.begin():
        today = await get_today(session)
        result = await sweep_and_store(session, today)
    return SweepOut(
        today=today,
        changes=[f"{c.rule_id} → {c.after} ({fmt_date(today)})" for c in result.changes],
        notifications_sent=len(result.notifications),
    )
