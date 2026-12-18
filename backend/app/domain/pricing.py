"""GLM model premium, manual rule application, what-if pricing. See `.claude/skills/pricing-engine`."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.domain.dates import add_months, fmt_date
from app.domain.lifecycle import is_enforced
from app.domain.types import Building, RuleState, Tenant

log = logging.getLogger("chesterton.pricing")

CRORE = 10_000_000
SPRINKLER_MODEL_CREDIT = 0.85
GlmTable = Mapping[tuple[str, str], float]
"""(factor, level) → relativity, e.g. ('flood_zone', 'high') → 1.20; base rate is ('base_rate', 'per_mille')."""

PREMIUM_EFFECTS = ("multiplier", "discount_cap", "min_premium")
KNOWN_SCOPE_KEYS = frozenset(
    {
        "campus",
        "has_server_room",
        "occupancy",
        "uses_lpg",
        "has_sprinklers",
        "building_has_ev_chargers",
        "min_sum_insured",
        "transaction",
        "model",
    }
)


def round2(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------- bands
def building_age_band(year_built: int, today: date) -> str:
    age = today.year - year_built
    return "0-10" if age <= 10 else "11-15" if age <= 15 else "16+"


def sum_insured_band(sum_insured: float) -> str:
    if sum_insured < 10 * CRORE:
        return "<10cr"
    return "10-50cr" if sum_insured <= 50 * CRORE else ">50cr"


def claims_band(claims_last_3y: int) -> str:
    return "0" if claims_last_3y <= 0 else "1" if claims_last_3y == 1 else "2+"


# ---------------------------------------------------------------- model premium
@dataclass(frozen=True)
class FactorStep:
    factor: str
    level: str
    relativity: float
    running_premium: float


@dataclass(frozen=True)
class ModelPremium:
    sum_insured: float
    base_rate_per_mille: float
    base_premium: float
    steps: tuple[FactorStep, ...]
    premium: float


def _relativity(glm: GlmTable, factor: str, level: str) -> float:
    try:
        return glm[(factor, level)]
    except KeyError as exc:
        raise KeyError(f"GLM factor {factor}={level} is missing") from exc


def model_premium(
    tenant: Tenant,
    building: Building,
    glm: GlmTable,
    today: date,
    *,
    sum_insured: float | None = None,
    claims_last_3y: int = 0,
) -> ModelPremium:
    """SI × base rate / 1000 × occupancy × flood × sprinklers × age × SI band × gas suppression × claims."""
    si = float(sum_insured if sum_insured is not None else tenant.declared_sum_insured)
    base_rate = _relativity(glm, "base_rate", "per_mille")
    premium = si * base_rate / 1000
    base = premium
    levels = [
        ("occupancy", tenant.occupancy_type),
        ("flood_zone", building.flood_zone),
        ("sprinklers", "yes" if building.has_sprinklers else "no"),
        ("building_age", building_age_band(building.year_built, today)),
        ("sum_insured_band", sum_insured_band(si)),
        ("gas_suppression", "yes" if tenant.has_gas_suppression else "no"),
        ("claims_last_3y", claims_band(claims_last_3y)),
    ]
    steps: list[FactorStep] = []
    for factor, level in levels:
        rel = _relativity(glm, factor, level)
        premium *= rel
        steps.append(FactorStep(factor, level, rel, round2(premium)))
    return ModelPremium(si, base_rate, round2(base), tuple(steps), round2(premium))


# ---------------------------------------------------------------- scope
@dataclass(frozen=True)
class QuoteContext:
    start_date: date
    sum_insured: float
    claims_last_3y: int = 0
    renewal: bool = False
    campus_accumulation: float | None = None  # SI already held on campus (active policies)


def scope_matches(scope: Mapping[str, Any], tenant: Tenant, building: Building, ctx: QuoteContext) -> bool:
    """All keys must match. Unknown keys never match (and are logged)."""
    for key, expected in scope.items():
        if key not in KNOWN_SCOPE_KEYS:
            log.warning("Unknown rule scope key %r: rule does not match", key)
            return False
        if key == "campus":
            continue
        if key == "model":
            return False  # model-data rules don't apply to an individual quote
        if key == "has_server_room":
            actual: object = tenant.has_server_room or tenant.occupancy_type == "server_room"
        elif key == "occupancy":
            actual = tenant.occupancy_type
        elif key == "uses_lpg":
            actual = tenant.uses_lpg
        elif key == "has_sprinklers":
            actual = building.has_sprinklers
        elif key == "building_has_ev_chargers":
            actual = building.ev_chargers > 0
        elif key == "min_sum_insured":
            if ctx.sum_insured < float(expected):
                return False
            continue
        else:  # transaction
            actual = "renewal" if ctx.renewal else "new_business"
        if actual != expected:
            return False
    return True


# ---------------------------------------------------------------- rules
@dataclass(frozen=True)
class RuleStep:
    rule_id: str
    label: str
    effect_type: str
    before: float
    after: float
    impact: float


@dataclass(frozen=True)
class Flag:
    rule_id: str
    kind: str
    message: str
    blocking: bool = False


@dataclass(frozen=True)
class PriceResult:
    model: ModelPremium
    steps: tuple[RuleStep, ...]
    final_premium: float
    flags: tuple[Flag, ...]
    excluded_rule_ids: tuple[str, ...] = field(default_factory=tuple)

    @property
    def rules_impact(self) -> float:
        return round2(self.final_premium - self.model.premium)


def _label(rule: RuleState) -> str:
    return f"{rule.id} {rule.title}"


def _flag_for(rule: RuleState, tenant: Tenant, building: Building, ctx: QuoteContext) -> Flag | None:
    e = rule.effect_type
    if e == "process":
        return Flag(rule.id, "process", f"{rule.id}: {rule.title}")
    if e == "referral":
        limit = float(rule.effect_value or 0)
        return Flag(rule.id, "referral", f"{rule.id}: referral to Head of Underwriting (SI ≥ ₹{limit / CRORE:,.0f} Cr)")
    if e == "compliance":
        noc = building.fire_noc_valid_till
        if noc < ctx.start_date:
            return Flag(
                rule.id,
                "compliance",
                f"{rule.id}: {building.name} Fire NOC expired on {fmt_date(noc)}; cannot issue",
                True,
            )
        if noc < add_months(ctx.start_date, 12):
            return Flag(
                rule.id,
                "compliance",
                f"{rule.id}: {building.name} Fire NOC expires on {fmt_date(noc)}, during the policy year",
            )
        return None
    if e == "accumulation":
        if ctx.campus_accumulation is None or not rule.effect_value:
            return None
        pct = (ctx.campus_accumulation + ctx.sum_insured) / float(rule.effect_value) * 100
        return Flag(
            rule.id, "accumulation", f"{rule.id}: campus accumulation would reach {pct:.0f}% of the limit", pct > 100
        )
    if e == "cap_change":
        return Flag(
            rule.id,
            "cap_change",
            f"{rule.id}: renewal premium change capped at ±{float(rule.effect_value or 0) * 100:.0f}%",
        )
    return None  # data rules shape the model, not a quote


def price_quote(
    tenant: Tenant,
    building: Building,
    rules: Iterable[RuleState],
    glm: GlmTable,
    today: date,
    ctx: QuoteContext | None = None,
    *,
    without: Sequence[str] = (),
) -> PriceResult:
    """Model premium, then enforced rules in a fixed order: multipliers (by id), sprinkler cap, minimum premium.

    Lapsed/retired rules never apply; escalated critical rules still do. Non-premium rules become flags.
    """
    ctx = ctx or QuoteContext(start_date=today, sum_insured=float(tenant.declared_sum_insured))
    model = model_premium(tenant, building, glm, today, sum_insured=ctx.sum_insured, claims_last_3y=ctx.claims_last_3y)
    excluded = set(without)
    applicable = sorted(
        (r for r in rules if is_enforced(r) and r.id not in excluded and scope_matches(r.scope, tenant, building, ctx)),
        key=lambda r: r.id,
    )

    raw = model.premium
    steps: list[tuple[RuleState, float, float]] = []
    for effect in PREMIUM_EFFECTS:
        for rule in (r for r in applicable if r.effect_type == effect):
            value = float(rule.effect_value or 0)
            before = raw
            if effect == "multiplier":
                raw *= value
            elif effect == "discount_cap":
                if not building.has_sprinklers:
                    continue
                raw *= value / SPRINKLER_MODEL_CREDIT
            else:
                raw = max(raw, value)
            steps.append((rule, before, raw))

    flags = tuple(f for r in applicable if (f := _flag_for(r, tenant, building, ctx)) is not None)
    return PriceResult(
        model=model,
        steps=tuple(RuleStep(r.id, _label(r), r.effect_type, round2(b), round2(a), round2(a - b)) for r, b, a in steps),
        final_premium=round2(raw),
        flags=flags,
        excluded_rule_ids=tuple(sorted(excluded)),
    )


def price_without(
    tenant: Tenant,
    building: Building,
    rules: Iterable[RuleState],
    glm: GlmTable,
    today: date,
    rule_ids: Sequence[str],
    ctx: QuoteContext | None = None,
) -> PriceResult:
    """What-if: the same quote with these rules switched off."""
    return price_quote(tenant, building, rules, glm, today, ctx, without=rule_ids)
