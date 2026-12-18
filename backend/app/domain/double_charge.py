"""Double-charge detector: a manual rule loading a risk the GLM already prices."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from app.domain.pricing import SPRINKLER_MODEL_CREDIT, GlmTable, QuoteContext, scope_matches
from app.domain.types import Building, RuleState, Tenant

DOUBLE_CHARGE_EFFECTS = frozenset({"multiplier", "discount_cap"})


def is_double_charge(rule: RuleState) -> bool:
    return bool(rule.overlaps_glm_factor) and rule.effect_type in DOUBLE_CHARGE_EFFECTS


@dataclass(frozen=True)
class BuildingLoad:
    building_id: str
    building_name: str
    level: str
    model_relativity: float
    rule_factor: float
    combined_load: float
    tenants_affected: int


@dataclass(frozen=True)
class DoubleCharge:
    rule_id: str
    factor: str
    rows: tuple[BuildingLoad, ...]
    worst_case: str


def _level(factor: str, building: Building, tenants: list[Tenant]) -> str:
    if factor == "flood_zone":
        return building.flood_zone
    if factor == "sprinklers":
        return "yes" if building.has_sprinklers else "no"
    if factor == "occupancy":
        return "server_room" if any(t.occupancy_type == "server_room" for t in tenants) else tenants[0].occupancy_type
    raise ValueError(f"Unsupported overlap factor {factor!r}")


def _rule_factor(rule: RuleState) -> float:
    value = float(rule.effect_value or 1)
    return value / SPRINKLER_MODEL_CREDIT if rule.effect_type == "discount_cap" else value


def detect_double_charge(
    rule: RuleState,
    buildings: Iterable[Building],
    tenants: Iterable[Tenant],
    glm: GlmTable,
    today: date,
) -> DoubleCharge | None:
    """Per building: model relativity for the overlapping factor × the rule's factor = combined load."""
    if not is_double_charge(rule):
        return None
    factor = rule.overlaps_glm_factor or ""
    by_building: dict[str, list[Tenant]] = {}
    for t in tenants:
        by_building.setdefault(t.building_id, []).append(t)

    rows: list[BuildingLoad] = []
    rule_factor = _rule_factor(rule)
    for b in sorted(buildings, key=lambda x: (x.id == "HUB", x.id)):
        matched = [
            t
            for t in by_building.get(b.id, [])
            if scope_matches(
                rule.scope, t, b, QuoteContext(start_date=today, sum_insured=float(t.declared_sum_insured))
            )
        ]
        if not matched:
            continue
        level = _level(factor, b, matched)
        rel = glm.get((factor, level), 1.0)
        rows.append(
            BuildingLoad(b.id, b.name, level, rel, round(rule_factor, 4), round(rel * rule_factor, 4), len(matched))
        )

    return DoubleCharge(rule.id, factor, tuple(rows), _worst_case(rule, factor, rows))


def _worst_case(rule: RuleState, factor: str, rows: list[BuildingLoad]) -> str:
    if not rows:
        return f"{rule.id} overlaps the model's {factor} factor, but no current tenant is in scope."
    label = factor.replace("_", " ")
    if rule.effect_type == "discount_cap":
        return (
            f"The model already prices {label}: it gives a {round((1 - SPRINKLER_MODEL_CREDIT) * 100)}% credit, "
            f"and {rule.id} cuts it back to a combined {rows[0].combined_load:.2f} in {len(rows)} buildings."
        )
    top = max(rows, key=lambda r: r.combined_load)
    low = min(rows, key=lambda r: r.model_relativity)
    sentence = (
        f"The model already prices {label}. With {rule.id} on top, {top.building_name} ({top.level}) carries a "
        f"combined {top.combined_load:.2f} load"
    )
    if low.building_id != top.building_id:
        sentence += f", and even {low.building_name} ({low.level}) carries {low.combined_load:.2f}"
    return sentence + "."


def double_charge_map(rules: Iterable[RuleState]) -> Mapping[str, bool]:
    return {r.id: is_double_charge(r) for r in rules}
