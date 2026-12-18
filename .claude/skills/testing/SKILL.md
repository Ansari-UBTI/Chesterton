---
name: testing
description: Testing conventions and the mandatory automated test list for Chesterton (Vitest unit tests for domain rules, Playwright e2e for the demo check). Use when writing, fixing or reviewing tests, or before claiming a feature is done.
---

# Testing

## Tools
- **Vitest** for `src/lib/domain/**/*.test.ts` (pure, fast, no network/DB). Coverage report via `vitest --coverage` (target ≥ 90% on `src/lib/domain`).
- **Playwright** `e2e/demo-check.spec.ts` against a running app with a test login bypass that only works when `E2E_TEST_MODE=true` and `NODE_ENV!=='production'`.
- Fixtures: `src/lib/domain/__fixtures__/seed.ts`: a typed copy of the relevant seed rows (rules R01–R13, users, buildings B01/B09/HUB, a few tenants, glm_factors). Keep in sync with `db/chesterton_neon.sql`.

## Mandatory tests (the hackathon scores "automated tests for the main rules")
Lifecycle
1. A standard rule with expiry before today and no renewal → `lapsed`, `lapsed_on = expiry + 1`.
2. A critical rule past expiry → `escalated`, not lapsed; still applied in pricing.
3. Renewal before expiry → stays active; new expiry = today + months.
4. Renewal longer than `review_period_months` → rejected.
5. Justification shorter than 40 chars → rejected.
6. Only the owner (or chief actuary for orphans, or admin) can decide; staff cannot.
7. Orphan detection when owner status = `left`.
8. Sweep is idempotent.
9. Lapsed rule can be revived only with a reason; gets a new expiry.
10. **Demo check:** seed fixture at 2026-12-18, advance to 2027-01-01 → exactly R01 & R04 lapsed, R06 escalated, all others unchanged.
11. Display status: Expiring within 30 days, Overdue after expiry before sweep.
Pricing
12. Model premium equals hand-calculated value for a fixture tenant.
13. Rules apply in order; min premium last.
14. Lapsed rules excluded; `priceWithout` lowers price.
15. Double-charge detector flags R01, R02, R04 only.
Savings
16. Hours saved for R13 at a given date equals formula result.
17. Overcharge removed sums premium impacts in the 12 months before lapse.
Parsing
18. AI output schemas (zod) reject malformed objects (no network: test schemas directly).

## Conventions
- Test names read as business sentences: `it('lapses an unrenewed standard rule the day after expiry')`.
- Arrange with fixtures, one behaviour per test, no snapshot tests for logic.
- CI runs `npm run lint && npm run typecheck && npm test` on every push and PR.
