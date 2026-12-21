# Chesterton build plan

Stack: **React + Vite + TypeScript SPA** (`frontend/`) + **FastAPI / Python 3.12** (`backend/`), Neon Postgres + pgvector,
Microsoft Entra ID (MSAL React + JWT validation), Azure OpenAI. Specs: `CLAUDE.md` + `.claude/skills/*`
(skills win on detail, `PROMPT_1_CLAUDE_CODE.md` wins on scope and stack).

## Decisions
- **DB is the source of truth.** SQLAlchemy 2.0 models mirror `db/chesterton_neon.sql` exactly. No Alembic, no `create_all`.
- **"Today"** = `app_settings.simulated_today`, read through `get_today(session)`; domain functions take `today` as a parameter.
- **Auth**: SPA gets an Entra access token for `api://<API_CLIENT_ID>/access_as_user`; FastAPI validates it against the tenant JWKS
  (`iss`, `aud`, `exp`, `scp`). `/api/me` maps email → `auth_identities` → `users` (admin emails → their own admin user, else a new staff user; demo people never sign in).
- **No persona switch** (removed 2026-12-21): only real people sign in; admins create people and roles in Admin → Users & roles.
- **Sign-in config lives in the backend only**: the SPA calls `GET /api/auth/config` (public IDs) at startup; no `VITE_ENTRA_*`.
  `ENTRA_AUTH_MODE=id_token` (default) works with any registration that has a SPA platform (validates the ID token);
  `access_token` mode needs an exposed `access_as_user` scope. Redirect path from `ENTRA_REDIRECT_PATH` (default `/`).
- **Single `frontend/.env`** (committed, public): only `VITE_API_BASE_URL`.
- **Test login**: backend-only `E2E_TEST_MODE` (`Bearer test:<email>`) for automated tests; refused in production. No dev sign-in UI.
- **TypeScript 6.0.x** (not 7.x): typescript-eslint supports `<6.1`.
- **Layout**: `frontend/` and `backend/` are self-contained (install and run inside each folder). No root `package.json`; the database is Neon only (no local DB).
- Errors are RFC 7807 JSON (`type`, `title`, `detail`, `status`).
- **Expiring = 14 days or less** (user requirement, overrides the skill's 30); `app_settings.expiring_window_days` (30) is the dashboard "due for review" horizon.
- **Orphans** keep `owner_user_id` (history), but accountability (decisions, reminders) passes to the Chief Actuary until she reassigns.
- Domain tests are **pytest** (the domain lives in the FastAPI backend); Vitest covers frontend logic.

## Phases
### Phase 0: Read and plan
- [x] Read CLAUDE.md, all six skills, `db/chesterton_neon.sql`
- [x] Write this plan

### Phase 1: Foundation
- [x] git init, `.gitignore`, first commit of the starter kit
- [x] `backend/`: uv project, settings, async engine, SQLAlchemy models for every table, RFC 7807 errors, request-timing middleware
- [x] Entra JWT validation (cached JWKS), `get_current_user` (real → effective user), `require_role`, persona switch cookie
- [x] `/api/me`, `/api/settings/today`, `/api/session/view-as`, `/api/health`, CORS
- [x] `frontend/`: Vite + React + TS strict, Tailwind v4 + shadcn-style components, Dusk tokens (light/dark), ThemeProvider
- [x] React Router data router with lazy routes + auth guard, TanStack Query, typed API client (`openapi-typescript`)
- [x] MSAL React (redirect flow) + bearer token on every request
- [x] App shell: collapsible sidebar, glass top bar with simulated date pill, persona banner, user menu, theme toggle
- [x] `/login` page (sunset horizon hero, fence silhouette, Microsoft button)
- [x] Self-contained `frontend/` (npm scripts incl. `gen:api`) and `backend/` (uv), README with run steps
- [x] Verify: `npm run build`, `npm run lint`, `npm run typecheck`, `npm test`, backend starts, `/api/me` + persona switch with dev sign-in (checked against a temporary local Postgres, since removed)
- [ ] Verify `/api/me` with a real Entra token (needs real Entra app registrations + `backend/.env` / `frontend/.env.local`)
- [x] Verify against Neon (needs real `DATABASE_URL`)

### Phase 2: Domain + tests
- [x] `backend/app/domain/`: lifecycle (display status, creation validation, decide, revive, request revival, reassign, sweep), notifications (14/7/1-day reminders, email preview), pricing (model premium, rules, flags, price_without), double_charge, scorecard, savings
- [x] Display statuses: active, expiring (≤ 14 days), overdue (transitional, before the sweep), lapsed, renewed, escalated, orphaned (accountable = Chief Actuary U07), restored
- [x] `backend/tests/domain/fixtures.py` (typed copy of seed rows) + pytest suite incl. boundaries (14 days, expiry day, day after) and the demo check
- [x] AI schema validation tests (Pydantic): Phase 4

### Phase 3: Core screens + notifications
- [x] Additive migration `backend/app/db/migrations/001_notification_reminders.sql` (`notifications.dedupe_key`, `created_at`, indexes), applied at API start, by `app.db.migrate` and after `app.scripts.seed`
- [x] APIs: rules list/detail/history/cost reports, decisions (justify/renew/lighten/let lapse), revive, revival request, reassign, people, cost reports (+ options, mine), dashboard, inbox, notifications (read, read-all, email preview)
- [x] Time Machine (`/api/admin/time-machine`), Reset demo (`/api/admin/reset-demo`, then reminders for the seed date), cron sweep (`/api/cron/lapse-sweep`, Bearer CRON_SECRET)
- [x] Screens: dashboard (8 KPIs, expiry timeline, hours by rule, lapsed/hours-saved chart, R10 gauge, needs attention, recent changes, lapse banner), rules register (URL filters, density), rule detail (scorecard, double charge, history, cost reports, source highlight, owner card, justify & decide, reassign, restore/request revival), report cost, inbox
- [x] Top bar: Time Machine popover (+7/+14/+30/date/reset) with sunset toasts, notifications bell with unread count, rules in ⌘K
- [x] Playwright-only test sign-in (`VITE_E2E_TEST_LOGIN` build flag + backend `E2E_TEST_MODE`)

### Phase 4: AI layer
- [x] `app/ai/client.py` wrapper + `app/obs` (traces, spans, llm_calls, cost)
- [x] Embed script, RAG retrieval, graph context
- [x] 7 features: Rule Finder, Ask Chesterton (SSE), Justification Checker, Double-Charge explainer, Lighter-Rule, What-If, Cost Report Parser
- [x] Chat drawer UI with citations

### Phase 5: Visual layer
- [x] Campus view, Quote Workbench waterfall + what-if, Fence Map + full knowledge graph

### Phase 6: Admin
- [x] Usage & Metrics, trace waterfall, users & identities, settings (model pricing, USD→INR)

### Phase 7: Hardening
- [x] CI (frontend + backend jobs), lapse-sweep scheduled workflow
- [ ] Playwright demo check
- [x] Error/loading states, code-splitting, `vercel.json`, README draft
- [ ] Dockerfile (only if the API goes to Azure)
- [ ] Final `npm run build && npm test`
