"""Dashboard KPIs and charts. All dates are relative to the simulated today."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser
from app.db.models import Policy, Rule, RuleHistory, RuleReview
from app.db.session import get_session
from app.db.settings import get_expiring_window_days
from app.domain.lifecycle import EXPIRING_WITHIN_DAYS
from app.domain.savings import deals_lost_to_active_rules, savings
from app.services.rules_view import load_rule_context, person_ref, summary

router = APIRouter(prefix="/api", tags=["dashboard"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
ROLLOUT = date(2026, 7, 1)


class KpisOut(BaseModel):
    active: int
    expiring: int
    orphaned: int
    lapsed: int
    escalated: int
    hours_saved: float
    overcharge_removed: float
    deals_lost: int
    deals_lost_premium: float
    renewed_with_weak_reason: int


class TimelineItem(BaseModel):
    rule_id: str
    title: str
    expiry_date: date
    days_left: int
    display_status: str
    tier: str
    is_orphan: bool


class HoursByRule(BaseModel):
    rule_id: str
    title: str
    hours_lost: float
    deal_value_lost: float
    status: str


class MonthPoint(BaseModel):
    month: str  # YYYY-MM
    lapsed: int
    hours_saved: float


class Accumulation(BaseModel):
    rule_id: str
    limit: float
    used: float
    percent: float
    status: str


class AttentionItem(BaseModel):
    rule_id: str
    title: str
    reason: str
    severity: Literal["high", "medium", "low"]
    display_status: str
    days_left: int
    accountable_name: str


class ChangeItem(BaseModel):
    id: str
    rule_id: str
    event: str
    event_date: date
    actor_name: str
    details: str | None


class DashboardOut(BaseModel):
    today: date
    expiring_window_days: int
    review_window_days: int
    kpis: KpisOut
    expiry_timeline: list[TimelineItem]
    hours_by_rule: list[HoursByRule]
    lapsed_over_time: list[MonthPoint]
    accumulation: Accumulation | None
    needs_attention: list[AttentionItem]
    recent_changes: list[ChangeItem]


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


@router.get("/dashboard", response_model=DashboardOut, summary="Dashboard KPIs and charts")
async def dashboard(_: CurrentUser, session: SessionDep) -> DashboardOut:
    rc = await load_rule_context(session)
    today = rc.today
    review_window = await get_expiring_window_days(session)
    views = {r.id: summary(rc, r) for r in rc.rules}

    sv = savings(rc.rules, rc.reports, rc.impacts, today)
    lost = deals_lost_to_active_rules(rc.rules, rc.impacts, today)
    weak = int(
        await session.scalar(
            select(func.count(func.distinct(RuleReview.rule_id)))
            .join(Rule, Rule.id == RuleReview.rule_id)
            .where(
                RuleReview.decision.in_(("renew", "lighten")),
                RuleReview.ai_grade.in_(("weak", "missing_evidence")),
                Rule.status == "active",
            )
        )
        or 0
    )
    kpis = KpisOut(
        active=sum(1 for r in rc.rules if r.status == "active"),
        expiring=sum(1 for v in views.values() if v["is_expiring"]),
        orphaned=sum(1 for v in views.values() if v["is_orphan"] and v["is_enforced"]),
        lapsed=sum(1 for r in rc.rules if r.status == "lapsed"),
        escalated=sum(1 for r in rc.rules if r.status == "escalated"),
        hours_saved=sv.hours_saved,
        overcharge_removed=sv.overcharge_removed_per_year,
        deals_lost=lost.count,
        deals_lost_premium=lost.premium_quoted,
        renewed_with_weak_reason=weak,
    )

    horizon = today + timedelta(days=90)
    timeline = sorted(
        (
            TimelineItem(
                rule_id=r.id,
                title=r.title,
                expiry_date=r.expiry_date,
                days_left=views[r.id]["days_left"],
                display_status=views[r.id]["display_status"],
                tier=r.tier,
                is_orphan=views[r.id]["is_orphan"],
            )
            for r in rc.rules
            if r.status in {"active", "escalated"} and r.expiry_date <= horizon
        ),
        key=lambda t: t.expiry_date,
    )

    hours = sorted(
        (
            HoursByRule(
                rule_id=r.id,
                title=r.title,
                hours_lost=(card := rc.scorecard(r)).hours_lost,
                deal_value_lost=card.deal_value_lost,
                status=views[r.id]["display_status"],
            )
            for r in rc.rules
        ),
        key=lambda h: h.hours_lost,
        reverse=True,
    )

    series: list[MonthPoint] = []
    y, m = ROLLOUT.year, ROLLOUT.month
    while (y, m) <= (today.year, today.month):
        point = min(_month_end(y, m), today)
        lapsed_rules = [r for r in rc.rules if r.status == "lapsed" and r.lapsed_on and r.lapsed_on <= point]
        hours_then = savings(lapsed_rules, rc.reports, rc.impacts, point).hours_saved
        series.append(MonthPoint(month=f"{y}-{m:02d}", lapsed=len(lapsed_rules), hours_saved=hours_then))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    accumulation: Accumulation | None = None
    r10 = rc.rule("R10")
    if r10 and r10.effect_value:
        used = float(
            await session.scalar(
                select(func.coalesce(func.sum(Policy.sum_insured), 0)).where(Policy.status == "active")
            )
            or 0
        )
        accumulation = Accumulation(
            rule_id="R10",
            limit=r10.effect_value,
            used=used,
            percent=round(used / r10.effect_value * 100, 1),
            status=views["R10"]["display_status"],
        )

    attention: list[AttentionItem] = []
    for r in rc.rules:
        v = views[r.id]
        name = v["accountable"]["name"]
        if r.status == "escalated":
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason="Critical rule escalated: Chief Actuary must decide",
                    severity="high",
                    display_status=v["display_status"],
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
        elif v["display_status"] == "overdue":
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason="Past expiry: the next sweep will act",
                    severity="high",
                    display_status="overdue",
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
        elif v["is_orphan"] and v["is_enforced"]:
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason=f"Owner {v['owner']['name']} has left: nobody stands behind it",
                    severity="high",
                    display_status=v["display_status"],
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
        elif v["is_expiring"]:
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason=f"Expires in {v['days_left']} days without a decision"
                    if v["days_left"]
                    else "Expires today",
                    severity="high" if v["days_left"] <= 7 else "medium",
                    display_status=v["display_status"],
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
        elif v["is_enforced"] and v["double_charge"] and v["verdict"] == "weak_case_to_keep":
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason="Double charges the model with a weak case to keep",
                    severity="medium",
                    display_status=v["display_status"],
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
        elif r.status == "active" and 0 <= v["days_left"] <= review_window:
            attention.append(
                AttentionItem(
                    rule_id=r.id,
                    title=r.title,
                    reason=f"Due for review within {review_window} days",
                    severity="low",
                    display_status=v["display_status"],
                    days_left=v["days_left"],
                    accountable_name=name,
                )
            )
    order = {"high": 0, "medium": 1, "low": 2}
    attention.sort(key=lambda a: (order[a.severity], a.days_left))

    hist = (
        await session.scalars(
            select(RuleHistory)
            .where(RuleHistory.event != "date_advanced")
            .order_by(RuleHistory.event_date.desc(), RuleHistory.is_seed, RuleHistory.id.desc())
            .limit(10)
        )
    ).all()
    changes = [
        ChangeItem(
            id=h.id,
            rule_id=h.rule_id,
            event=h.event,
            event_date=h.event_date,
            actor_name="Chesterton"
            if h.actor_id == "system"
            else person_ref(rc.people.get(h.actor_id), h.actor_id)["name"],
            details=h.details,
        )
        for h in hist
    ]

    return DashboardOut(
        today=today,
        expiring_window_days=EXPIRING_WITHIN_DAYS,
        review_window_days=review_window,
        kpis=kpis,
        expiry_timeline=timeline,
        hours_by_rule=hours,
        lapsed_over_time=series,
        accumulation=accumulation,
        needs_attention=attention,
        recent_changes=changes,
    )
