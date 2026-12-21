"""Lifecycle services: run the pure sweep against the DB, Time Machine, Reset demo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AppSetting, RuleHistory
from app.db.repo import (
    add_notifications,
    apply_rule_state,
    cost_report_facts,
    history_row,
    load_people,
    load_rule_rows,
    new_id,
    quote_impacts,
    reporters_by_rule,
    sent_notification_keys,
    to_rule_state,
)
from app.db.settings import SIMULATED_TODAY, get_today
from app.domain.dates import fmt_date
from app.domain.lifecycle import run_sweep
from app.domain.savings import Savings, savings
from app.domain.types import SweepResult
from app.errors import UnprocessableRule


async def sweep_and_store(session: AsyncSession, today: date) -> SweepResult:
    """Lapse / escalate / flag orphans / send reminders for `today`. Caller owns the transaction."""
    rows = await load_rule_rows(session, for_update=True)
    rules = [to_rule_state(r) for r in rows]
    result = run_sweep(
        rules,
        await load_people(session),
        today,
        sent_keys=await sent_notification_keys(session, rules),
        reporters=await reporters_by_rule(session),
    )
    by_id = {r.id: r for r in rows}
    for change in result.changes:
        apply_rule_state(by_id[change.rule_id], change.rule)
    session.add_all(history_row(e) for e in result.events)
    await add_notifications(session, result.notifications)
    await session.flush()
    return result


async def current_savings(session: AsyncSession, today: date) -> Savings:
    rules = [to_rule_state(r) for r in await load_rule_rows(session)]
    return savings(rules, await cost_report_facts(session), await quote_impacts(session), today)


@dataclass(frozen=True)
class TimeTravel:
    from_date: date
    to_date: date
    result: SweepResult
    savings_before: Savings
    savings_after: Savings


async def advance_time(session: AsyncSession, actor_id: str, *, days: int | None, to: date | None) -> TimeTravel:
    """Move the simulated date forward and run the sweep (never backwards: use Reset demo)."""
    today = await get_today(session)
    target = to if to is not None else today + timedelta(days=days or 0)
    if target <= today:
        raise UnprocessableRule(
            f"The Time Machine only moves forward from {fmt_date(today)}. Use Reset demo to go back."
        )
    before = await current_savings(session, today)
    setting = await session.get(AppSetting, SIMULATED_TODAY)
    if setting is None:
        session.add(AppSetting(key=SIMULATED_TODAY, value=target.isoformat()))
    else:
        setting.value = target.isoformat()
    result = await sweep_and_store(session, target)
    for change in result.changes:
        session.add(
            RuleHistory(
                id=new_id("H"),
                rule_id=change.rule_id,
                event="date_advanced",
                actor_id=actor_id,
                event_date=target,
                details=f"Time Machine: {fmt_date(today)} → {fmt_date(target)}.",
                is_seed=False,
            )
        )
    await session.flush()
    after = await current_savings(session, target)
    return TimeTravel(today, target, result, before, after)


async def reset_demo(session: AsyncSession) -> tuple[date, SweepResult]:
    """Restore the seeded demo (`chesterton_reset_demo()`), then send the reminders due on the seed date."""
    await session.execute(text("SELECT chesterton_reset_demo()"))
    session.expire_all()
    today = await get_today(session)
    return today, await sweep_and_store(session, today)
