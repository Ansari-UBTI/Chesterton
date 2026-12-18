# Copilot instructions: Chesterton

You are working on **Chesterton**, a GitHub Copilot hackathon app: every insurance pricing rule must have an owner, a reason and an expiry date, and it **lapses unless its owner justifies it**. Commercial Fire line, DLF Porur campus (Block 1–10 + The Hub). **All data is made-up.**

Read `CLAUDE.md` first. Detailed specs live in `.claude/skills/*/SKILL.md` (domain, rule-lifecycle, pricing-engine, azure-ai-features, ui-design-system, testing). Follow them.

## Always
- Next.js App Router + TypeScript strict; Server Actions validated with zod; permission check on the effective user.
- Business "today" = `getToday()` (reads `app_settings.simulated_today`), never `new Date()` in domain logic.
- Pure domain logic in `src/lib/domain` with Vitest tests; write or update tests with every logic change.
- All model calls via `src/lib/ai/client.ts` (records tokens, cost, latency, traces). Deployments from env, prices from `model_pricing`.
- Critical rules escalate, never lapse. Lapsed rules are kept and can be revived.
- INR formatting via `formatINR()`. UI per `ui-design-system`.
- Conventional commits; update `docs/AI_DEV_LOG.md` with what Copilot did.

## Never
- Drop or recreate DB tables from code (DB is seeded from `db/chesterton_neon.sql`).
- Let AI output change a rule's status without a human action.
- Put secrets in client components or logs.
