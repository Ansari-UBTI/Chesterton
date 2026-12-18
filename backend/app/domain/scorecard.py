"""Rule scorecard (cost vs benefit) and the deterministic verdict shown before any AI explanation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.domain.dates import add_months
from app.domain.types import ClaimFact, CostReportFact, QuoteImpact, RuleState

CLAIM_CAUSE_BY_RULE = {"R01": "flood", "R02": "ups_battery_fire", "R03": "kitchen_fire", "R12": "ev_fire"}

Verdict = Literal["strong_case_to_keep", "review", "weak_case_to_keep"]


@dataclass(frozen=True)
class Scorecard:
    rule_id: str
    window_start: date
    hours_lost: float
    deal_value_lost: float
    premium_added: float
    lost_quotes_with_rule: int
    quotes_affected: int
    related_claims_since_created: int
    related_claims_amount: float
    model_already_prices: str | None
    verdict: Verdict
    verdict_reasons: tuple[str, ...]


def _verdict(rule: RuleState, today: date, hours: float, claims: int) -> tuple[Verdict, tuple[str, ...]]:
    overlap = rule.overlaps_glm_factor
    if (overlap and claims <= 2) or (hours > 40 and claims == 0):
        reasons = []
        if overlap and claims <= 2:
            reasons.append(
                f"The model already prices {overlap.replace('_', ' ')} "
                f"and only {claims} related claims since it was created."
            )
        if hours > 40 and claims == 0:
            reasons.append(f"Staff lost {hours:.0f} hours to it in the last 12 months with no related claims.")
        return "weak_case_to_keep", tuple(reasons)
    young = add_months(rule.created_on, 24) > today
    if rule.is_critical:
        return "strong_case_to_keep", ("Critical rule (legal or model safety).",)
    if not overlap and claims >= 1 and young:
        return "strong_case_to_keep", (
            "The model has no variable for this risk.",
            f"{claims} related claims since it was created less than 2 years ago.",
        )
    return "review", ("Mixed evidence: the owner should explain what still justifies it.",)


def build_scorecard(
    rule: RuleState,
    cost_reports: Iterable[CostReportFact],
    quote_impacts: Iterable[QuoteImpact],
    claims: Iterable[ClaimFact],
    today: date,
) -> Scorecard:
    """Cost side over the 12 months up to today; benefit side since the rule was created."""
    start = add_months(today, -12)
    reports = [c for c in cost_reports if c.rule_id == rule.id and start <= c.report_date <= today]
    impacts = [q for q in quote_impacts if q.rule_id == rule.id and start <= q.quote_date <= today]
    cause = CLAIM_CAUSE_BY_RULE.get(rule.id)
    related = [c for c in claims if cause and c.cause == cause and rule.created_on < c.loss_date <= today]

    hours = sum(c.hours_lost for c in reports)
    verdict, reasons = _verdict(rule, today, hours, len(related))
    return Scorecard(
        rule_id=rule.id,
        window_start=start,
        hours_lost=round(hours, 1),
        deal_value_lost=round(sum(c.deal_value_lost for c in reports), 2),
        premium_added=round(sum(q.premium_impact for q in impacts), 2),
        lost_quotes_with_rule=sum(1 for q in impacts if q.outcome == "lost" and q.premium_impact > 0),
        quotes_affected=len(impacts),
        related_claims_since_created=len(related),
        related_claims_amount=float(sum(c.amount for c in related)),
        model_already_prices=rule.overlaps_glm_factor,
        verdict=verdict,
        verdict_reasons=reasons,
    )
