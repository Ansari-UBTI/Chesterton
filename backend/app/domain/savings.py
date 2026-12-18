"""Savings KPIs from lapsed rules: hours saved, overcharge removed, and deals lost to active rules."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.dates import add_months, months_between
from app.domain.types import CostReportFact, QuoteImpact, RuleState

HOURS_BASELINE_DAYS = 90
OVERCHARGE_EFFECTS = frozenset({"multiplier", "discount_cap"})


def hours_saved_for_rule(rule: RuleState, cost_reports: Iterable[CostReportFact], today: date) -> float:
    """(Hours reported in the 90 days before lapse) / 3 per month × months since the lapse."""
    if rule.status != "lapsed" or rule.lapsed_on is None or today <= rule.lapsed_on:
        return 0.0
    start = rule.lapsed_on - timedelta(days=HOURS_BASELINE_DAYS)
    baseline = sum(
        c.hours_lost for c in cost_reports if c.rule_id == rule.id and start <= c.report_date < rule.lapsed_on
    )
    return baseline / 3 * months_between(rule.lapsed_on, today)


def overcharge_removed_for_rule(rule: RuleState, quote_impacts: Iterable[QuoteImpact]) -> float:
    """₹/yr: premium the rule added on quotes in the 12 months before it lapsed (pricing rules only)."""
    if rule.status != "lapsed" or rule.lapsed_on is None or rule.effect_type not in OVERCHARGE_EFFECTS:
        return 0.0
    start = add_months(rule.lapsed_on, -12)
    return sum(
        q.premium_impact for q in quote_impacts if q.rule_id == rule.id and start <= q.quote_date < rule.lapsed_on
    )


@dataclass(frozen=True)
class Savings:
    hours_saved: float
    overcharge_removed_per_year: float
    by_rule: dict[str, tuple[float, float]]  # rule id → (hours saved, overcharge removed)


def savings(
    rules: Iterable[RuleState],
    cost_reports: Iterable[CostReportFact],
    quote_impacts: Iterable[QuoteImpact],
    today: date,
) -> Savings:
    reports = list(cost_reports)
    impacts = list(quote_impacts)
    by_rule: dict[str, tuple[float, float]] = {}
    for rule in rules:
        if rule.status != "lapsed":
            continue
        by_rule[rule.id] = (hours_saved_for_rule(rule, reports, today), overcharge_removed_for_rule(rule, impacts))
    return Savings(
        hours_saved=round(sum(h for h, _ in by_rule.values()), 1),
        overcharge_removed_per_year=round(sum(o for _, o in by_rule.values()), 2),
        by_rule=by_rule,
    )


@dataclass(frozen=True)
class DealsLost:
    count: int
    premium_quoted: float
    quote_ids: tuple[str, ...]


def deals_lost_to_active_rules(
    rules: Iterable[RuleState], quote_impacts: Iterable[QuoteImpact], today: date
) -> DealsLost:
    """Lost quotes in the last 12 months where a rule that is still in force added premium."""
    active = {r.id for r in rules if r.status in {"active", "escalated"}}
    start = add_months(today, -12)
    lost: dict[str, float] = {}
    for q in quote_impacts:
        if q.rule_id in active and q.outcome == "lost" and q.premium_impact > 0 and start <= q.quote_date <= today:
            lost[q.quote_id] = q.final_premium
    return DealsLost(len(lost), round(sum(lost.values()), 2), tuple(sorted(lost)))
