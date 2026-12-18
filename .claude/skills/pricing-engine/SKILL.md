---
name: pricing-engine
description: How Chesterton calculates the GLM model premium, applies manual rules in order, previews what-if prices and detects double charging. Use when building the quote workbench, waterfall chart, what-if simulator, scorecards or the double-charge detector.
---

# Pricing engine (`src/lib/domain/pricing.ts`)

## Model premium (GLM v4.2, table `glm_factors`)
```
model = SI × base_rate_per_mille / 1000
        × occupancy[tenant.occupancy_type]
        × flood_zone[building.flood_zone]
        × sprinklers[building.has_sprinklers ? 'yes' : 'no']
        × building_age[band(today.year - year_built)]   // 0-10, 11-15, 16+
        × sum_insured_band[<10cr | 10-50cr | >50cr]
        × gas_suppression[tenant.has_gas_suppression ? 'yes' : 'no']
        × claims_last_3y[0 | 1 | 2+]
```
Return a breakdown array `{factor, level, relativity, runningPremium}` for the UI.

## Applying rules (only rules whose effective status is `active` or `escalated`)
Order matters and must be deterministic:
1. `multiplier` rules in id order, if scope matches: `premium × effect_value`
2. `discount_cap`: if building has sprinklers → `premium × (effect_value / 0.85)` (cap 15% credit to 10%)
3. `min_premium`: `max(premium, effect_value)`
4. Non-premium rules (`process`, `referral`, `compliance`, `accumulation`, `data`) produce **flags** not amounts: e.g. "Survey required", "Referral to Head of UW (SI ≥ ₹100 Cr)", "Fire NOC expires before start date", "Accumulation would reach 91%".

Scope matching (`scope` JSON): `{"campus":"all"}` always; `{"has_server_room":true}` matches tenant.has_server_room OR occupancy server_room; `{"occupancy":"food_court","uses_lpg":true}`; `{"has_sprinklers":true}`; `{"building_has_ev_chargers":true}` (ev_chargers > 0); `{"min_sum_insured":N}`; `{"transaction":"renewal"}` (only when renewal flag). Unknown keys → no match + console warning.

Output: `{ modelPremium, steps: [{ruleId, label, before, after, impact}], finalPremium, flags[] }`. Round to 2 decimals only at the end.

`priceWithout(ruleIds[])` = same calculation with those rules excluded → what-if.

## Double-charge detector (`doubleCharge.ts`)
A rule is flagged when `overlaps_glm_factor` is not null **and** the effect is `multiplier` or `discount_cap`.
For each building, compute combined load = model relativity for that factor × rule multiplier. Example R01: Block 1–3 high → 1.20 × 1.25 = **1.50**; Block 8–10 low → 1.00 × 1.25 = **1.25 on a low-flood building**. Return per-building table + "worst case" sentence; AI only phrases the explanation.

## Formatting
`formatINR(n)`: ₹ with Indian grouping; ≥ 1 Cr → "₹12.5 Cr", ≥ 1 L → "₹4.2 L". Percent with 1 decimal.

## Must-test cases
- Model premium for a known tenant equals hand calculation.
- R01 adds exactly 25% of the running premium.
- Min premium lifts a small Hub shop to ₹25,000.
- Lapsed rules are excluded; escalated rules are still applied.
- `priceWithout(['R01'])` < full price for every tenant.
- Double-charge flags R01, R02, R04 and not R03, R12.
