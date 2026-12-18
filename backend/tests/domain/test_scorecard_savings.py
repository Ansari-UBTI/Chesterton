"""Scorecard verdicts and the savings KPIs (hours saved, overcharge removed, deals lost)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.domain.savings import (
    deals_lost_to_active_rules,
    hours_saved_for_rule,
    overcharge_removed_for_rule,
    savings,
)
from app.domain.scorecard import build_scorecard
from app.domain.types import CostReportFact, QuoteImpact
from tests.domain.fixtures import EV_CLAIMS, FLOOD_CLAIMS, R13_REPORTS, RULES, SEED_TODAY


def test_hours_saved_for_r13_follows_the_formula() -> None:
    # 90 days before 1 Nov 2026 = from 3 Aug: 4 + 5 + 4 + 1 + 4 + 1.5 + 0.5 = 20 h (July reports excluded)
    expected = 20 / 3 * (47 / 30.44)  # 1 Nov → 18 Dec = 47 days
    assert hours_saved_for_rule(RULES["R13"], R13_REPORTS, SEED_TODAY) == pytest.approx(expected)


def test_hours_saved_is_zero_for_rules_still_in_force() -> None:
    assert hours_saved_for_rule(RULES["R04"], R13_REPORTS, SEED_TODAY) == 0


def test_hours_saved_grows_with_time_since_the_lapse() -> None:
    later = hours_saved_for_rule(RULES["R13"], R13_REPORTS, date(2027, 1, 1))
    assert later > hours_saved_for_rule(RULES["R13"], R13_REPORTS, SEED_TODAY)


def test_overcharge_removed_sums_premium_impacts_in_the_12_months_before_lapse() -> None:
    r01 = replace(RULES["R01"], status="lapsed", lapsed_on=date(2027, 1, 1))
    impacts = [
        QuoteImpact("Q1", "R01", date(2025, 12, 31), "won", 99_000),  # older than 12 months: excluded
        QuoteImpact("Q2", "R01", date(2026, 1, 1), "lost", 40_000),
        QuoteImpact("Q3", "R01", date(2026, 12, 31), "won", 60_000),
        QuoteImpact("Q4", "R02", date(2026, 6, 1), "won", 77_000),  # other rule
    ]
    assert overcharge_removed_for_rule(r01, impacts) == 100_000


def test_process_rules_remove_no_overcharge() -> None:
    impacts = [QuoteImpact("Q1", "R13", date(2026, 9, 1), "won", 0)]
    assert overcharge_removed_for_rule(RULES["R13"], impacts) == 0


def test_savings_totals_only_lapsed_rules() -> None:
    result = savings(RULES.values(), R13_REPORTS, [], SEED_TODAY)
    assert set(result.by_rule) == {"R13"}
    assert result.hours_saved == pytest.approx(10.3, abs=0.05)


def test_deals_lost_counts_lost_quotes_where_an_active_rule_added_premium() -> None:
    impacts = [
        QuoteImpact("Q1", "R01", date(2026, 3, 1), "lost", 30_000, 150_000),
        QuoteImpact("Q1", "R04", date(2026, 3, 1), "lost", 5_000, 150_000),  # same quote counted once
        QuoteImpact("Q2", "R13", date(2026, 4, 1), "lost", 1, 90_000),  # lapsed rule
        QuoteImpact("Q3", "R01", date(2026, 5, 1), "won", 30_000, 120_000),
        QuoteImpact("Q4", "R01", date(2025, 5, 1), "lost", 30_000, 120_000),  # older than 12 months
    ]
    lost = deals_lost_to_active_rules(RULES.values(), impacts, SEED_TODAY)
    assert (lost.count, lost.quote_ids, lost.premium_quoted) == (1, ("Q1",), 150_000)


# ---------------------------------------------------------------- scorecard
def test_r01_has_a_weak_case_overlapping_the_model_with_few_claims() -> None:
    card = build_scorecard(
        RULES["R01"],
        [CostReportFact("R01", date(2026, 6, 1), 6), CostReportFact("R01", date(2025, 6, 1), 100)],
        [QuoteImpact("Q9", "R01", date(2026, 9, 1), "lost", 25_000)],
        FLOOD_CLAIMS,
        SEED_TODAY,
    )
    assert card.verdict == "weak_case_to_keep"
    assert card.hours_lost == 6  # only the last 12 months
    assert card.related_claims_since_created == 2  # CLM-0007 was before the rule
    assert card.lost_quotes_with_rule == 1


def test_r12_has_a_strong_case_no_model_variable_and_a_recent_claim() -> None:
    rule = replace(RULES["R12"], created_on=date(2025, 7, 1))
    card = build_scorecard(rule, [], [], EV_CLAIMS, SEED_TODAY)
    assert card.verdict == "strong_case_to_keep"


def test_critical_rules_always_have_a_strong_case() -> None:
    assert build_scorecard(RULES["R06"], [], [], [], SEED_TODAY).verdict == "strong_case_to_keep"


def test_many_hours_and_no_claims_is_a_weak_case() -> None:
    reports = [CostReportFact("R05", date(2026, 10, 1), 45)]
    assert build_scorecard(RULES["R05"], reports, [], [], SEED_TODAY).verdict == "weak_case_to_keep"


def test_mixed_evidence_needs_review() -> None:
    assert build_scorecard(RULES["R03"], [], [], [], SEED_TODAY).verdict == "review"
