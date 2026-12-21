"""Read models for rules: one context load per request, then summaries/details built from pure functions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Rule
from app.db.repo import (
    claim_facts,
    cost_report_facts,
    last_lifecycle_events,
    load_people,
    load_rule_rows,
    quote_impacts,
    to_rule_state,
)
from app.db.settings import get_today
from app.domain.double_charge import is_double_charge
from app.domain.lifecycle import (
    EXPIRING_WITHIN_DAYS,
    accountable_owner_id,
    can_decide,
    days_until_expiry,
    display_status,
    is_enforced,
    is_orphan,
)
from app.domain.savings import hours_saved_for_rule, overcharge_removed_for_rule
from app.domain.scorecard import Scorecard, build_scorecard
from app.domain.types import ClaimFact, CostReportFact, Person, QuoteImpact, RuleState
from app.format import format_inr


@dataclass
class RuleContext:
    today: date
    rules: list[RuleState]
    rows: dict[str, Rule]
    people: dict[str, Person]
    last_events: dict[str, str]
    reports: list[CostReportFact]
    impacts: list[QuoteImpact]
    claims: list[ClaimFact]

    def rule(self, rule_id: str) -> RuleState | None:
        return next((r for r in self.rules if r.id == rule_id), None)

    def owner(self, rule: RuleState) -> Person | None:
        return self.people.get(rule.owner_user_id)

    def scorecard(self, rule: RuleState) -> Scorecard:
        return build_scorecard(rule, self.reports, self.impacts, self.claims, self.today)


async def load_rule_context(session: AsyncSession) -> RuleContext:
    rows = await load_rule_rows(session)
    return RuleContext(
        today=await get_today(session),
        rules=[to_rule_state(r) for r in rows],
        rows={r.id: r for r in rows},
        people=await load_people(session),
        last_events=await last_lifecycle_events(session),
        reports=await cost_report_facts(session),
        impacts=await quote_impacts(session),
        claims=await claim_facts(session),
    )


def person_ref(p: Person | None, fallback_id: str = "") -> dict[str, Any]:
    if p is None:
        return {"id": fallback_id, "name": fallback_id or "Unknown", "title": "", "status": "left", "role": "staff"}
    return {"id": p.id, "name": p.name, "title": p.title, "status": p.status, "role": p.role}


def effect_label(rule: RuleState) -> str:
    v = rule.effect_value
    match rule.effect_type:
        case "multiplier" if v is not None:
            pct = (v - 1) * 100
            return f"{'+' if pct >= 0 else ''}{pct:.0f}% premium"
        case "discount_cap" if v is not None:
            return f"Sprinkler credit capped at {round((1 - v) * 100)}%"
        case "min_premium" if v is not None:
            return f"Minimum {format_inr(v, compact=False)}"
        case "referral" if v is not None:
            return f"Refer SI ≥ {format_inr(v)}"
        case "accumulation" if v is not None:
            return f"Campus limit {format_inr(v)}"
        case "data" if v is not None:
            return f"Exclude claims > {format_inr(v)}"
        case "cap_change" if v is not None:
            return f"±{v * 100:.0f}% at renewal"
        case "compliance":
            return "Valid Fire NOC required"
        case "process":
            return "Process step"
    return rule.effect_type.replace("_", " ")


def summary(ctx: RuleContext, rule: RuleState) -> dict[str, Any]:
    owner = ctx.owner(rule)
    days = days_until_expiry(rule, ctx.today)
    card = ctx.scorecard(rule)
    status = display_status(rule, owner, ctx.today, last_event=ctx.last_events.get(rule.id))
    return {
        "id": rule.id,
        "title": rule.title,
        "description": rule.description,
        "rule_type": rule.rule_type,
        "tier": rule.tier,
        "effect_type": rule.effect_type,
        "effect_value": rule.effect_value,
        "effect_label": effect_label(rule),
        "scope": rule.scope,
        "status": rule.status,
        "display_status": status.value,
        "days_left": days,
        "expiry_date": rule.expiry_date,
        "lapsed_on": rule.lapsed_on,
        "last_renewed_on": rule.last_renewed_on,
        "created_on": rule.created_on,
        "review_period_months": rule.review_period_months,
        "owner": person_ref(owner, rule.owner_user_id),
        "accountable": person_ref(ctx.people.get(accountable_owner_id(rule, owner))),
        "is_orphan": is_orphan(owner),
        "is_enforced": is_enforced(rule),
        "is_expiring": rule.status == "active" and 0 <= days <= EXPIRING_WITHIN_DAYS,
        "double_charge": is_double_charge(rule),
        "overlaps_glm_factor": rule.overlaps_glm_factor,
        "hours_lost_12m": card.hours_lost,
        "lost_quotes_12m": card.lost_quotes_with_rule,
        "verdict": card.verdict,
        "source_document_id": ctx.rows[rule.id].source_document_id if rule.id in ctx.rows else None,
    }


def permissions(ctx: RuleContext, rule: RuleState, actor: Person) -> dict[str, Any]:
    owner = ctx.owner(rule)
    lapsed = rule.status == "lapsed"
    chief_or_admin = actor.is_admin or (actor.role == "owner" and actor.is_chief_actuary)
    return {
        "can_decide": can_decide(rule, owner, actor)
        and (rule.status == "escalated" or (rule.status == "active" and ctx.today <= rule.expiry_date)),
        "can_reassign": chief_or_admin and rule.status in {"active", "escalated"},
        "can_revive": lapsed
        and (
            actor.is_admin
            or (actor.role == "owner" and (actor.id == accountable_owner_id(rule, owner) or actor.is_chief_actuary))
        ),
        "can_request_revival": lapsed,
        "can_report_cost": is_enforced(rule),
        "max_months": rule.review_period_months,
    }


def rule_savings(ctx: RuleContext, rule: RuleState) -> dict[str, float] | None:
    if rule.status != "lapsed":
        return None
    return {
        "hours_saved": round(hours_saved_for_rule(rule, ctx.reports, ctx.today), 1),
        "overcharge_removed": round(overcharge_removed_for_rule(rule, ctx.impacts), 2),
    }


_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    {
        "the",
        "a",
        "an",
        "of",
        "in",
        "on",
        "for",
        "to",
        "and",
        "or",
        "with",
        "at",
        "by",
        "is",
        "was",
        "are",
        "be",
        "it",
        "this",
        "that",
        "from",
        "as",
        "rs",
        "all",
        "every",
    }
)


def best_matching_sentence(body: str, reason: str) -> str | None:
    """The sentence in the source memo that best matches the rule's recorded reason (for highlighting)."""
    target = {w for w in _WORD.findall(reason.lower()) if w not in _STOP}
    if not target:
        return None
    best, best_score = None, 0.0
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", body):
        words = {w for w in _WORD.findall(sentence.lower()) if w not in _STOP}
        if not words:
            continue
        score = len(words & target) / len(target)
        if score > best_score:
            best, best_score = sentence.strip(), score
    return best if best_score >= 0.2 else None
