# CLAUDE.md: Chesterton

> *Every rule is a fence. Find out why it's there, or let it go.*
> GitHub Copilot hackathon project. **All data is made-up.** Insurer: Shield General Insurance. Line: Commercial Fire. Location: DLF Porur campus (Block 1–10 × 10 floors + The Hub mall).

## What this app does
Every pricing / underwriting rule has an **owner, reason and expiry date**. A rule **lapses automatically** unless its owner justifies it before expiry. Staff report what each rule costs them. The dashboard shows expiring, lapsed and orphaned rules and hours saved. AI finds rules in old memos, explains them, grades justifications, flags double-charging against the GLM and suggests lighter rules. **AI advises, humans decide.**

## Stack
Next.js App Router + TypeScript strict · Tailwind + shadcn/ui · Drizzle + Neon (`@neondatabase/serverless`) + pgvector · Auth.js v5 Microsoft Entra ID · Azure OpenAI (`openai` SDK, deployments from env) · Vitest + Playwright · Vercel.

## Commands
```bash
npm run dev          # local dev
npm run build        # must pass before every commit to main
npm run lint && npm run typecheck
npm test             # vitest (domain rules)
npm run test:e2e     # playwright demo check (needs dev server + DB)
npm run embed        # embed documents into document_chunks (ada-002)
```

## Folder map
```
src/app/(auth)/login          login page
src/app/(app)/...             dashboard, rules, rules/[id], rules/import, report, quotes, campus, graph, inbox
src/app/(app)/admin/...       usage, traces/[id], users, settings
src/app/api/...               auth, chat (stream), cron/lapse-sweep, upload
src/lib/domain/               PURE business logic (lifecycle, pricing, scorecard, savings, doubleCharge) + *.test.ts
src/lib/db/                   drizzle schema (matches db/chesterton_neon.sql), queries
src/lib/ai/                   client wrapper, features/*, prompts/*, rag, graph-context
src/lib/obs/                  traces, spans, llm call recording, cost calc
src/lib/auth/                 auth config, role guard, persona switch
src/components/               ui (shadcn), charts, graph, campus, chat
db/chesterton_neon.sql        schema + seed (SOURCE OF TRUTH; never drop tables from code)
```

## Non-negotiable rules
1. **DB is the source of truth.** Match `db/chesterton_neon.sql`. No destructive migrations.
2. **"Today" is `app_settings.simulated_today`**, never `new Date()` for business logic. Use `getToday()`.
3. **Domain logic is pure and tested.** No DB/AI inside `src/lib/domain`. Write the test first.
4. **Server-side permission checks** on the *effective* user (persona switch) in every action/route.
5. **Critical-tier rules never lapse silently**: they become `escalated` and stay enforced.
6. **Lapsed ≠ deleted.** Keep history; allow revival with a reason.
7. **All AI calls go through `src/lib/ai/client.ts`** (records trace, tokens, cost, latency). Numbers come from code; AI only explains, extracts, grades, suggests.
8. **Never hard-code model/deployment names or prices.** Env for deployments, `model_pricing` table for prices.
9. Money is INR, show as ₹ with Indian grouping (₹1,25,000; crores as "₹12.5 Cr"). Use `formatINR()`.
10. UI follows `.claude/skills/ui-design-system`. No default-looking shadcn pages.
11. Conventional commits. After each phase add an entry to `docs/AI_DEV_LOG.md`.

## Demo check (must always pass)
Time Machine +14 days (18 Dec 2026 → 1 Jan 2027): **R04 → lapsed, R01 → lapsed, R06 → escalated**. Reset demo = `SELECT chesterton_reset_demo();`.

## Skills (read before working in that area)
- `chesterton-domain`: story, personas, rules R01–R13, glossary
- `rule-lifecycle`: state machine, sweep, renew/lighten/lapse/revive, scorecard & savings formulas
- `pricing-engine`: GLM premium, rule application order, double-charge detection
- `azure-ai-features`: Azure OpenAI client, 7 AI features, RAG, graph context, chatbot, observability & cost
- `ui-design-system`: tokens, layout, components, page patterns
- `testing`: mandatory test list and conventions
