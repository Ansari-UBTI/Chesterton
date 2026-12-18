"""Structured outputs for the AI features. Every model answer is validated against one of these.

Strict JSON-schema outputs can't carry free-form objects, so rule scopes travel as JSON strings
(`scope_json`) and are parsed and checked here.
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RuleType = Literal[
    "loading", "discount_cap", "process", "data", "capping", "minimum_premium", "referral", "accumulation", "regulatory"
]
EffectType = Literal[
    "multiplier",
    "discount_cap",
    "min_premium",
    "referral",
    "process",
    "data",
    "cap_change",
    "accumulation",
    "compliance",
]
OwnerRole = Literal["pricing_actuary", "head_of_underwriting", "chief_actuary"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _scope(value: str) -> str:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError("scope_json must be a JSON object") from exc
    if not isinstance(parsed, dict) or not parsed:
        raise ValueError('scope_json must be a non-empty JSON object, e.g. {"campus": "all"}')
    return value


# ---------------------------------------------------------------- 1. Rule Finder
class ExtractedRule(_Strict):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=2000)
    rule_type: RuleType
    tier: Literal["critical", "standard", "light"]
    effect_type: EffectType
    effect_value: float | None = Field(description="Only a number stated in the text, else null (e.g. +15% → 1.15).")
    scope_json: str = Field(description='JSON object, e.g. {"occupancy": "retail"} or {"campus": "all"}')
    original_reason: str = Field(min_length=3, max_length=1000)
    suggested_owner_role: OwnerRole
    suggested_review_months: int = Field(ge=1, le=24)
    evidence_quote: str = Field(max_length=300, description="Verbatim quote from the document, 25 words or fewer.")
    confidence: float = Field(ge=0, le=1)

    @field_validator("scope_json")
    @classmethod
    def _valid_scope(cls, v: str) -> str:
        return _scope(v)

    @field_validator("evidence_quote")
    @classmethod
    def _short_quote(cls, v: str) -> str:
        if len(v.split()) > 30:
            raise ValueError("evidence_quote must be 25 words or fewer")
        return v

    def scope(self) -> dict[str, Any]:
        value: dict[str, Any] = json.loads(self.scope_json)
        return value


class RuleFinderResult(_Strict):
    rules: list[ExtractedRule] = Field(max_length=12)


# ---------------------------------------------------------------- 3. Justification Checker
class JustificationGrade(_Strict):
    grade: Literal["strong", "weak", "missing_evidence"]
    reasons: list[str] = Field(min_length=1, max_length=6)
    what_would_make_it_strong: str = Field(max_length=1200)
    cites: list[str] = Field(max_length=10, description="Source ids used, e.g. D15, CLM-0007, R01")


# ---------------------------------------------------------------- 5. Lighter-Rule Suggester
class LighterRule(_Strict):
    proposal_title: str = Field(min_length=3, max_length=200)
    new_effect_value: float | None
    new_scope_json: str
    rationale: str = Field(max_length=1500)
    expected_hours_saved_per_quarter: float = Field(ge=0, le=2000)
    protection_kept: str = Field(max_length=800)

    @field_validator("new_scope_json")
    @classmethod
    def _valid_scope(cls, v: str) -> str:
        return _scope(v)

    def scope(self) -> dict[str, Any]:
        value: dict[str, Any] = json.loads(self.new_scope_json)
        return value


# ---------------------------------------------------------------- 7. Cost Report Parser
class ParsedCostReport(_Strict):
    rule_ids: list[str] = Field(max_length=4)
    hours_lost: float = Field(ge=0, le=500)
    deal_value_lost: float | None = Field(ge=0)
    quote_id: str | None
    tenant_name: str | None
    confidence: float = Field(ge=0, le=1)
    summary: str = Field(max_length=300, description="One-line note to store with the report.")

    @field_validator("rule_ids")
    @classmethod
    def _rule_ids(cls, v: list[str]) -> list[str]:
        cleaned = [r.strip().upper() for r in v]
        for r in cleaned:
            if not (r.startswith("R") and r[1:].isdigit()):
                raise ValueError(f"{r!r} is not a rule id like R01")
        return cleaned
