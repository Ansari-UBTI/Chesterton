"""Pricing engine: GLM model premium, manual rules in order, what-if, and double-charge detection."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from app.domain.double_charge import detect_double_charge, is_double_charge
from app.domain.pricing import QuoteContext, model_premium, price_quote, price_without
from tests.domain.fixtures import BUILDINGS, GLM, RULES, SEED_TODAY, TENANTS

ALL_RULES = list(RULES.values())


def price(tenant_id: str, rules: list = ALL_RULES, today: date = SEED_TODAY, **kw: object):  # type: ignore[type-arg, no-untyped-def]
    t = TENANTS[tenant_id]
    return price_quote(t, BUILDINGS[t.building_id], rules, GLM, today, **kw)  # type: ignore[arg-type]


def test_model_premium_matches_the_hand_calculation_for_ventura_byte() -> None:
    # Q0001 (31 Jan 2024): 32.37 Cr × 0.40‰ × it_office 1.00 × high flood 1.20 × sprinklers 0.85 × age 16+ 1.08
    t = TENANTS["T003"]
    m = model_premium(t, BUILDINGS["B01"], GLM, date(2024, 1, 31), sum_insured=323_700_000)
    assert m.premium == 142_635.17
    assert [s.factor for s in m.steps][:3] == ["occupancy", "flood_zone", "sprinklers"]


def test_model_premium_uses_size_band_gas_suppression_and_claims() -> None:
    t = TENANTS["T013"]  # Umbra: server room, 120 Cr, gas suppression, Block 4 (2010 → 16 yrs at seed)
    m = model_premium(t, BUILDINGS["B04"], GLM, SEED_TODAY, claims_last_3y=1)
    expected = 1_200_000_000 * 0.40 / 1000 * 1.35 * 1.10 * 0.85 * 1.08 * 0.92 * 0.90 * 1.10
    assert m.premium == pytest.approx(expected, abs=0.01)


def test_r01_adds_exactly_25_percent_of_the_running_premium() -> None:
    result = price("T003")
    step = next(s for s in result.steps if s.rule_id == "R01")
    assert step.impact == pytest.approx(step.before * 0.25, abs=0.01)


def test_rules_apply_multipliers_first_then_sprinkler_cap_then_minimum_premium_last() -> None:
    result = price("T044")  # Chettinad Kitchen: small LPG food-court tenant in The Hub
    assert [s.rule_id for s in result.steps] == ["R01", "R03", "R12", "R04", "R08"]  # The Hub has EV chargers
    assert [s.effect_type for s in result.steps][-1] == "min_premium"


def test_minimum_premium_lifts_a_small_hub_shop_to_25000() -> None:
    result = price("T044")
    assert result.model.premium < 25_000
    assert result.final_premium == 25_000


def test_ventura_byte_final_premium_reproduces_the_seeded_quote() -> None:
    t = TENANTS["T003"]
    ctx = QuoteContext(start_date=date(2024, 1, 31), sum_insured=323_700_000)
    result = price_quote(t, BUILDINGS["B01"], ALL_RULES, GLM, date(2024, 1, 31), ctx)
    assert result.final_premium == 188_781.84  # Q0001 final premium


def test_lapsed_rules_are_excluded_from_the_price() -> None:
    lapsed_r01 = [replace(r, status="lapsed") if r.id == "R01" else r for r in ALL_RULES]
    assert "R01" not in {s.rule_id for s in price("T003", lapsed_r01).steps}
    assert price("T003", lapsed_r01).final_premium < price("T003").final_premium


def test_escalated_critical_rules_still_apply() -> None:
    escalated = [replace(r, status="escalated") if r.id == "R10" else r for r in ALL_RULES]
    ctx = QuoteContext(start_date=SEED_TODAY, sum_insured=1_650_000_000, campus_accumulation=5_000_000_000)
    result = price("T021", escalated, ctx=ctx)
    assert any(f.rule_id == "R10" for f in result.flags)


@pytest.mark.parametrize("tenant_id", sorted(TENANTS))
def test_price_without_r01_is_lower_for_every_tenant(tenant_id: str) -> None:
    t = TENANTS[tenant_id]
    full = price(tenant_id)
    what_if = price_without(t, BUILDINGS[t.building_id], ALL_RULES, GLM, SEED_TODAY, ["R01"])
    assert what_if.final_premium < full.final_premium or full.final_premium == 25_000
    assert what_if.excluded_rule_ids == ("R01",)


def test_process_referral_and_compliance_rules_become_flags_not_money() -> None:
    talon = price("T021")
    kinds = {f.rule_id: f.kind for f in talon.flags}
    assert kinds["R05"] == "process"
    assert kinds["R09"] == "referral"  # 165 Cr ≥ 100 Cr
    assert all(s.effect_type in {"multiplier", "discount_cap", "min_premium"} for s in talon.steps)
    hub = price("T041")
    noc = next(f for f in hub.flags if f.rule_id == "R11")
    assert "31 Dec 2026" in noc.message
    assert not noc.blocking


def test_an_expired_fire_noc_blocks_issue() -> None:
    result = price("T041", today=date(2027, 1, 2))
    assert next(f for f in result.flags if f.rule_id == "R11").blocking


# ---------------------------------------------------------------- double charge
def test_double_charge_detector_flags_r01_r02_and_r04_only() -> None:
    assert sorted(r.id for r in ALL_RULES if is_double_charge(r)) == ["R01", "R02", "R04"]


def test_r01_stacks_to_150_percent_in_block_1_and_125_percent_in_low_flood_block_8() -> None:
    result = detect_double_charge(RULES["R01"], BUILDINGS.values(), TENANTS.values(), GLM, SEED_TODAY)
    assert result is not None
    loads = {row.building_id: row.combined_load for row in result.rows}
    assert loads["B01"] == pytest.approx(1.50)
    assert loads["B09"] == pytest.approx(1.25)  # low flood zone, still loaded
    assert "1.25" in result.worst_case


def test_r02_overlaps_the_server_room_occupancy_factor() -> None:
    result = detect_double_charge(RULES["R02"], BUILDINGS.values(), TENANTS.values(), GLM, SEED_TODAY)
    assert result is not None
    server_rows = [row for row in result.rows if row.level == "server_room"]
    assert server_rows
    assert all(row.combined_load == pytest.approx(1.35 * 1.40) for row in server_rows)


def test_rules_without_a_model_overlap_have_no_double_charge() -> None:
    assert detect_double_charge(RULES["R03"], BUILDINGS.values(), TENANTS.values(), GLM, SEED_TODAY) is None
    assert detect_double_charge(RULES["R12"], BUILDINGS.values(), TENANTS.values(), GLM, SEED_TODAY) is None
