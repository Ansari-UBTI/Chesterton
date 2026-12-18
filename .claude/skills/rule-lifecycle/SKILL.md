---
name: rule-lifecycle
description: State machine and formulas for rule expiry, lapse, escalation, renewal, lightening, revival, orphan detection, scorecards and hours-saved. Use when implementing or testing anything about rule status, the Time Machine, the cron sweep, owner decisions, or dashboard KPIs.
---

# Rule lifecycle

All functions here are **pure** (`src/lib/domain/lifecycle.ts`, `scorecard.ts`, `savings.ts`) and take `today` as a parameter (from `app_settings.simulated_today`).

## Stored vs derived status
Stored `rules.status`: `active | lapsed | escalated | retired`.
Derived display status (`getDisplayStatus(rule, owner, today, windowDays=30)`):
1. stored `lapsed` → **Lapsed**
2. stored `escalated` → **Escalated**
3. `expiry_date < today` and still `active` → **Overdue** (sweep will act)
4. `expiry_date - today ≤ windowDays` → **Expiring**
5. else **Active**
Flag `isOrphan = owner.status === 'left'` (shown as an extra badge, any status).

## Sweep (`runSweep(rules, owners, today) → { changes[], events[], notifications[] }`)
For each rule with stored `active` and `expiry_date < today`:
- tier `critical` → `escalated`; notify chief actuary (U07); event `escalated`. **Stays enforced.**
- otherwise → `lapsed`, `lapsed_on = expiry_date + 1 day`; event `lapsed` (actor `system`); notify owner (or chief actuary if orphan) and all staff who reported cost on it ("Good news: R01 no longer applies").
Idempotent: running twice changes nothing new. A pending review does **not** prevent lapse; only a renew/lighten decision does.

**Time Machine** (admin): set `simulated_today` forward (+7, +14, +30, or pick date, never backwards except via Reset), then run sweep, write `date_advanced` event, return changes for the UI animation. Cron `/api/cron/lapse-sweep` runs the same sweep with the simulated date.

## Owner decisions (`decide(rule, actor, input, today)`)
Who may decide: current owner; chief actuary for orphans and escalations; admin.
- **renew**: requires justification ≥ 40 chars; `months` 1..`review_period_months`; `expiry = today + months`; `last_renewed_on = today`; status `active`. Escalated rules can be renewed by chief actuary/admin.
- **lighten**: same as renew + updates `effect_value`/`scope`/`description` from the (editable) proposal; event `lightened` with before/after.
- **let_lapse**: immediate `lapsed`, `lapsed_on = today`.
- Store a `rule_reviews` row with AI grade + feedback. **AI grade never blocks**; a renewal with a weak grade is allowed but shown as "Renewed with weak reason" on the dashboard.
- **reassign** (chief actuary/admin): change `owner_user_id`, event `reassigned`, notify new owner.
- **revive** (anyone requests, owner/chief decides): lapsed → active with new expiry ≤ review period, requires reason, event `revived`.
Reject decisions on `retired` rules. Reject renew if `months > review_period_months`.

## Scorecard (`buildScorecard(rule, data, today)`)
Cost side (last 12 months up to today):
- `hoursLost` = Σ cost_reports.hours_lost
- `dealValueLost` = Σ cost_reports.deal_value_lost
- `premiumAdded` = Σ quote_rules.premium_impact on quotes in window
- `lostQuotesWithRule` = count of lost quotes where impact > 0
Benefit side:
- `relatedClaimsSinceCreated` (cause mapping: R01 flood, R02 ups_battery_fire, R03 kitchen_fire, R12 ev_fire) and their total amount
- `modelAlreadyPrices` = overlaps_glm_factor present (see pricing-engine)
Verdict (deterministic, shown before AI): `strong_case_to_keep | review | weak_case_to_keep`:
- weak if (overlaps factor AND related claims since creation ≤ 2) OR (hoursLost > 40 AND no related claims)
- strong if tier critical OR (no overlap AND related claims since creation ≥ 1 AND rule created < 2 years ago)
- else review

## Savings KPIs (`savings.ts`)
- **Hours saved** for a lapsed rule = (hours reported in the 90 days before `lapsed_on`) / 3 × months between `lapsed_on` and today (fractional months = days/30.44). Sum over lapsed rules.
- **Overcharge removed (₹/yr)** for a lapsed multiplier/discount_cap rule = Σ premium_impact on quotes in the 12 months before `lapsed_on`.
- **Deals lost linked to active rules** = lost quotes in last 12 months where an active rule added premium.

## Expected results on seed data
- At 2026-12-18: R13 lapsed; R01, R04, R06 expiring; R01 orphan; R03, R02 expiring within 30 days (R02 at 28 days).
- After +14d (2027-01-01): R01, R04 lapsed; R06 escalated; nothing else changes.
