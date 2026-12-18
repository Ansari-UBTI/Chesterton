"""AI output schemas reject malformed objects (no network: the schemas are tested directly)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from app.ai.client import sanitize
from app.ai.rag import chunk_text
from app.ai.schemas import ExtractedRule, JustificationGrade, LighterRule, ParsedCostReport, RuleFinderResult
from app.obs.cost import Price, cost_usd

GOOD_RULE: dict[str, Any] = {
    "title": "+15% loading for Hub shops storing aerosols",
    "description": "Add 15% for Hub retail tenants that store perfume or aerosol stock.",
    "rule_type": "loading",
    "tier": "standard",
    "effect_type": "multiplier",
    "effect_value": 1.15,
    "scope_json": '{"occupancy": "retail"}',
    "original_reason": "Aerosol stock fire at a Hub perfume shop in 2024.",
    "suggested_owner_role": "pricing_actuary",
    "suggested_review_months": 6,
    "evidence_quote": "add a 15% loading for Hub retail tenants storing aerosol stock",
    "confidence": 0.9,
}


def test_rule_finder_accepts_a_well_formed_rule() -> None:
    result = RuleFinderResult.model_validate({"rules": [GOOD_RULE]})
    assert result.rules[0].scope() == {"occupancy": "retail"}


@pytest.mark.parametrize(
    "patch",
    [
        {"tier": "urgent"},
        {"effect_type": "surcharge"},
        {"scope_json": "not json"},
        {"scope_json": "[1, 2]"},
        {"scope_json": "{}"},
        {"confidence": 1.4},
        {"suggested_review_months": 0},
        {"evidence_quote": " ".join(["word"] * 40)},
        {"title": ""},
        {"unexpected": "field"},
    ],
)
def test_rule_finder_rejects_malformed_rules(patch: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ExtractedRule.model_validate({**GOOD_RULE, **patch})


def test_rule_finder_rejects_a_missing_field() -> None:
    broken = {k: v for k, v in GOOD_RULE.items() if k != "original_reason"}
    with pytest.raises(ValidationError):
        ExtractedRule.model_validate(broken)


def test_justification_grade_must_be_one_of_three_and_give_reasons() -> None:
    ok = {
        "grade": "weak",
        "reasons": ["Old incident in another city."],
        "what_would_make_it_strong": "Use 2026 tests.",
        "cites": ["D04"],
    }
    assert JustificationGrade.model_validate(ok).grade == "weak"
    with pytest.raises(ValidationError):
        JustificationGrade.model_validate({**ok, "grade": "excellent"})
    with pytest.raises(ValidationError):
        JustificationGrade.model_validate({**ok, "reasons": []})


def test_lighter_rule_needs_a_json_object_scope() -> None:
    base = {
        "proposal_title": "Only without gas suppression",
        "new_effect_value": 1.2,
        "new_scope_json": '{"has_server_room": true}',
        "rationale": "Gas suppression already cuts the risk.",
        "expected_hours_saved_per_quarter": 6,
        "protection_kept": "Unprotected server rooms still loaded.",
    }
    assert LighterRule.model_validate(base).scope() == {"has_server_room": True}
    with pytest.raises(ValidationError):
        LighterRule.model_validate({**base, "new_scope_json": "server rooms"})
    with pytest.raises(ValidationError):
        LighterRule.model_validate({**base, "expected_hours_saved_per_quarter": -1})


def test_cost_report_parser_normalises_rule_ids_and_rejects_bad_ones() -> None:
    base = {
        "rule_ids": [" r01 "],
        "hours_lost": 3,
        "deal_value_lost": 250000,
        "quote_id": None,
        "tenant_name": "Tessaract Labs",
        "confidence": 0.8,
        "summary": "Lost Tessaract deal; 3 h on the flood loading exception.",
    }
    assert ParsedCostReport.model_validate(base).rule_ids == ["R01"]
    with pytest.raises(ValidationError):
        ParsedCostReport.model_validate({**base, "rule_ids": ["flood rule"]})
    with pytest.raises(ValidationError):
        ParsedCostReport.model_validate({**base, "hours_lost": -2})


def test_emails_are_stripped_and_input_is_capped_before_reaching_the_model() -> None:
    assert sanitize("Mail priya.raman@shieldgeneral.demo now") == "Mail [email] now"
    assert len(sanitize("x" * 30_000)) == 20_000


def test_chunks_carry_the_document_id_for_citations_and_overlap() -> None:
    body = ". ".join(f"Sentence number {i} about flood loading" for i in range(200))
    chunks = chunk_text("D01", "Flood memo", body)
    assert len(chunks) > 1
    assert all(c.startswith("[D01] Flood memo\n") for c in chunks)
    assert chunks[0][-120:].split()[-1] in chunks[1]  # overlap carries text into the next chunk


def test_cost_is_null_until_pricing_is_entered_and_bills_cached_tokens_at_the_cached_rate() -> None:
    assert cost_usd(None, 1000, 0, 100) is None
    assert cost_usd(Price(None, None, None), 1000, 0, 100) is None
    # 1M prompt tokens of which 400k cached, 100k output: 0.6 × 2 + 0.4 × 0.5 + 0.1 × 8 = 2.2
    assert cost_usd(Price(2.0, 0.5, 8.0), 1_000_000, 400_000, 100_000) == pytest.approx(2.2)
