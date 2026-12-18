# PROMPT 1: Claude Code (Opus) – Build Chesterton end-to-end (React + Vite + TS / FastAPI)

> Paste everything below the line into Claude Code, from the repo root.
> The repo already contains `CLAUDE.md`, `.claude/skills/*`, `.github/*`, `db/chesterton_neon.sql`, `.env.example`, `demo/` and `docs/`.
> The Neon database is already created and seeded by running `db/chesterton_neon.sql`.

---

You are the lead engineer on **Chesterton**, our GitHub Copilot hackathon entry. Build a production-quality, deployable web app in this repo as a **React + Vite + TypeScript SPA** (`frontend/`) talking to a **FastAPI (Python)** backend (`backend/`).

## 0. Before you write any code
1. Read `CLAUDE.md` completely.
2. Read every skill in `.claude/skills/` (`chesterton-domain`, `rule-lifecycle`, `pricing-engine`, `azure-ai-features`, `ui-design-system`, `testing`). They are the specification for **behaviour, formulas, UI and tests**. If this prompt and a skill disagree, the skill wins for detail, this prompt wins for scope **and for the tech stack**. Where `CLAUDE.md` or a skill mentions Next.js, Server Actions, Drizzle, Auth.js, `src/lib/...` paths or the `openai` npm SDK, translate it to the equivalent in the stack below (see the mapping table in §2).
3. Read `db/chesterton_neon.sql`. **The database already exists and is seeded. It is the source of truth.** Do not create migrations that drop or recreate tables. Write SQLAlchemy 2.0 models that match it exactly (or reflect it); Alembic, if used at all, must never autogenerate destructive changes.
4. Check current official docs for: React, Vite, React Router, TanStack Query, shadcn/ui (Vite install), FastAPI, Pydantic v2, SQLAlchemy 2.0 (async) + asyncpg, pgvector-python, MSAL React (`@azure/msal-react`), Microsoft identity platform token validation (JWKS), Azure OpenAI v1 API with the `openai` Python SDK, @xyflow/react. Use current stable versions; do not invent APIs.
5. Write a short plan to `docs/PLAN.md` (phases + checklist) and keep it updated as you go.

## 1. Product in one paragraph
Shield General Insurance (made-up) prices **Commercial Fire** risks on the **DLF Porur campus (Block 1–10, each 10 floors, plus The Hub mall)** with a GLM pricing model. Over the years, manual rules were added on top of the model after one-off incidents (flood loading, server-room loading, survey for every policy, minimum premium…). Their reasons are forgotten, owners have left, and they make us expensive and slow. **Chesterton makes every rule prove it is still needed**: every rule has an owner, a reason and an expiry date; it **lapses automatically** unless its owner justifies it before expiry; staff report what each rule costs them; a dashboard shows expiring, lapsed and orphaned rules plus hours saved. AI helps find rules in old memos, explains why a rule exists, grades justifications, detects double-charging against the GLM and suggests lighter versions. **AI advises, humans decide.**

## 2. Tech stack (fixed)

### Frontend: `frontend/`
- **React (latest stable) + Vite + TypeScript strict** (`"strict": true`, `noUncheckedIndexedAccess`).
- **React Router** (data router, lazy routes) for pages; **TanStack Query** for all server state (query keys per resource; invalidate on mutation instead of `revalidatePath`).
- Tailwind CSS + shadcn/ui (Vite setup) + lucide-react + Recharts + @xyflow/react (knowledge graph) + motion + sonner + cmdk + a small `ThemeProvider` (shadcn Vite dark-mode pattern, replaces next-themes).
- Forms: react-hook-form + **zod** (client-side validation mirrors the backend Pydantic models).
- API client: typed client generated from FastAPI's OpenAPI schema (`openapi-typescript` + a thin `fetch` wrapper in `src/lib/api.ts`). Run `npm run gen:api` after backend schema changes. Never hand-write response types that the OpenAPI schema already defines.
- Auth: **MSAL React** (`@azure/msal-react`, `@azure/msal-browser`), single tenant, redirect flow. Acquire an access token for the API scope (`api://<API_CLIENT_ID>/access_as_user`) and send it as `Authorization: Bearer` on every request.
- Dev server proxies `/api` → `http://localhost:8000` (Vite `server.proxy`) so cookies and SSE work same-origin locally.
- Only `VITE_*` env vars reach the browser: `VITE_ENTRA_CLIENT_ID`, `VITE_ENTRA_TENANT_ID`, `VITE_API_SCOPE`, `VITE_API_BASE_URL`, `VITE_DEMO_MODE`. **No secrets in the frontend.**

### Backend: `backend/`
- **Python 3.12 + FastAPI** (async), **Pydantic v2** for every request/response model and settings (`pydantic-settings`), served by uvicorn. Package/deps managed with **uv** (`pyproject.toml` + `uv.lock`).
- DB: **Neon Postgres** via **SQLAlchemy 2.0 async + asyncpg** (pooled Neon connection string, `sslmode=require`). **pgvector** in the same DB for RAG (`document_chunks.embedding vector(1536)`) via `pgvector.sqlalchemy`.
- Auth: validate Entra ID access tokens in a FastAPI dependency (`PyJWT` + cached JWKS from the tenant's OpenID config; check `iss`, `aud`, `exp`, `scp`). Resolve the identity → persona → **effective user** (see §3) in a single `get_current_user` dependency that every router uses.
- AI: **Azure OpenAI** via the official **`openai` Python SDK** (`AzureOpenAI`/`AsyncAzureOpenAI` or v1 `base_url`). Chat deployment from `AZURE_OPENAI_CHAT_DEPLOYMENT` (gpt-6-sol). Embeddings from `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` (text-embedding-ada-002, 1536 dims). Structured outputs validated with **Pydantic** models. Never hard-code deployment names.
- PDF → text server-side with `pypdf`. File uploads via `UploadFile` with size/type limits.
- Streaming chat: `StreamingResponse` with **Server-Sent Events** (`text/event-stream`); frontend consumes with `fetch` + `ReadableStream` (EventSource can't send the bearer header).
- Lint/format/type: **ruff** + **mypy --strict** (or pyright strict).

### Tests
- **pytest** (+ pytest-asyncio) for pure domain rules in `backend/app/domain` — this is the mandatory suite from the `testing` skill.
- **Vitest** + React Testing Library for non-trivial frontend logic (formatters such as `formatINR()`, hooks).
- **Playwright** (one e2e for the demo check) in `e2e/`, running against Vite dev server + uvicorn.

### CI / Deploy
- CI: GitHub Actions with two jobs: **frontend** (`npm ci`, lint, typecheck, vitest, build) and **backend** (`uv sync`, ruff, mypy, pytest).
- Deploy: **frontend → Vercel** (static Vite build, SPA rewrite to `index.html`); **backend → Azure App Service (Linux, Python) or Azure Container Apps** with a `Dockerfile` in `backend/`. Configure CORS on the backend for the deployed frontend origin only.
- Daily lapse sweep: a scheduled **GitHub Actions workflow** (`.github/workflows/lapse-sweep.yml`, cron daily) calls `POST /api/cron/lapse-sweep` with header `Authorization: Bearer $CRON_SECRET`. The endpoint rejects anything else.

### Mapping from the skills / CLAUDE.md wording
| Skills say | Build this instead |
|---|---|
| Next.js App Router pages under `src/app/(app)/…` | React Router routes in `frontend/src/routes/…` |
| Server Components / Server Actions | FastAPI routers in `backend/app/api/…` + TanStack Query queries/mutations |
| `revalidatePath` | `queryClient.invalidateQueries` for the affected keys |
| zod-validated Server Action input | Pydantic request models (and zod on the client form) |
| Drizzle schema in `src/lib/db` | SQLAlchemy models + queries in `backend/app/db` |
| `src/lib/domain/*.ts` + `*.test.ts` | `backend/app/domain/*.py` + `backend/tests/domain/test_*.py` |
| `src/lib/ai/client.ts` | `backend/app/ai/client.py` |
| `src/lib/obs/*` | `backend/app/obs/*` |
| Auth.js v5 Entra ID | MSAL React (SPA) + JWT validation in FastAPI |
| `getToday()` | `get_today(session)` in `backend/app/db/settings.py` (reads `app_settings.simulated_today`); frontend reads it from `GET /api/settings/today` |
| `formatINR()` | `formatINR()` in `frontend/src/lib/format.ts` (and `format_inr()` on the backend for AI narratives) |
| `npm run embed` | `uv run python -m app.scripts.embed` (also exposed as `npm run embed` at repo root) |
| Vercel cron | GitHub Actions scheduled workflow (see above) |

## 3. Roles and access
Three roles in `users.role`: `staff`, `owner`, `admin`. (Hackathon requires two user roles: staff and process owners. Admin is extra.)

| Capability | staff | owner | admin |
|---|---|---|---|
| View dashboard, rules register, rule detail, campus, fence map | ✅ | ✅ | ✅ |
| Report rule cost (form or plain English) | ✅ | ✅ | ✅ |
| Quote workbench (price a tenant, see rule waterfall) | ✅ | ✅ | ✅ |
| Ask Chesterton chatbot | ✅ | ✅ | ✅ |
| Request revival of a lapsed rule | ✅ | ✅ | ✅ |
| Justify / renew / lighten / let lapse **own** rules | – | ✅ | ✅ |
| Rule Finder (import rules from memos) | – | ✅ | ✅ |
| Reassign orphaned rules, decide escalations | – | chief_actuary persona only | ✅ |
| Usage & Metrics, traces, users & roles, model pricing, Time Machine, Reset demo | – | – | ✅ |

**Login mapping (Microsoft Entra ID):** on the first authenticated API call (`GET /api/me`), the backend reads the token's email/UPN claim and looks up `auth_identities.email` → `users`. If missing and the email is in `ADMIN_EMAILS` → map to `U10` (admin). Otherwise create an `auth_identities` row mapped to a new `staff` user. Admin can remap any identity to any persona in Admin → Users.
**Demo persona switcher** (only when `DEMO_MODE=true` and real role is admin): "View as" dropdown in the top bar (Priya, Karthik, Suresh, Arjun, Lakshmi, Meena). `POST /api/session/view-as` stores the persona in an **httpOnly, signed cookie** (`itsdangerous`) — the backend ignores it unless the real user is admin and `DEMO_MODE=true`. Show a visible "Viewing as Arjun (Pricing Actuary)" banner, log it to `rule_history` only for actions taken. Enforce permissions on the server for the *effective* user in **every** FastAPI route (role-guard dependencies such as `require_role("owner")`, `require_rule_owner(rule_id)`). Frontend hiding of buttons is cosmetic only.

## 4. Pages (React Router)
Build all of these. Follow `ui-design-system` exactly. Every route is lazy-loaded and wrapped in an auth guard (MSAL `AuthenticatedTemplate` + role check from `/api/me`); admin/owner routes also have server-side guards.

1. **`/login`**: split screen. Left: animated sunset-horizon hero with a fence silhouette (pure SVG/CSS, no external images), product name, tagline *"Every rule is a fence. Find out why it's there, or let it go."*, three short value bullets. Right: glass card with **Sign in with Microsoft** button (official four-square Microsoft logo as inline SVG) that triggers MSAL `loginRedirect`, small "Demo data only" badge. Must look premium.
2. **`/dashboard`** (everyone): KPI cards (active, expiring ≤30d, orphaned, lapsed, escalated, **hours saved**, **overcharge removed ₹/yr**, deals lost linked to rules), expiry timeline (next 90 days), hours lost by rule (bar), lapsed-over-time line, campus accumulation gauge (R10), "Needs attention" list. All dates relative to `simulated_today`.
3. **`/rules`**: register table with search, filters (status, tier, owner, type) synced to URL search params, status pills, expiry countdown chips, orphan badge, double-charge badge. Row click → detail.
4. **`/rules/:id`**: header with status + countdown. Tabs: **Scorecard** (cost vs benefit, see `rule-lifecycle`), **Fence Map** (rule's knowledge graph), **History** (timeline), **Cost reports**, **Source** (original memo with highlighted reason). Right rail: owner card (shows "Left the company" if orphan), **Justify & decide** panel for the owner: justification textarea → AI Justification Checker → Renew (months ≤ review_period_months) / Lighten (AI Lighter-Rule suggestion, editable) / Let lapse. Staff see "Report cost" and "Request revival" (if lapsed).
5. **`/rules/import`** (owner/admin): **Rule Finder**: paste text or upload `.txt/.md/.pdf` (multipart to FastAPI; pdf → text server-side) → AI extracts candidate rules (title, effect, scope, reason, suggested owner role, tier, suggested expiry) → editable review cards → create rules + store document + embed chunks. Use `demo/rule_finder_demo_memo.txt` for the demo.
6. **`/report`**: plain-English box ("Lost the Tower… deal, 3 hrs on exception") → AI Cost Report Parser maps to rule(s), hours, deal value, quote → user confirms → saved. Also a classic form. Show "my reports" list.
7. **`/quotes`**: **Quote Workbench**: pick tenant (searchable) → shows building facts, GLM factor breakdown, then a **premium waterfall chart**: model premium → each active rule's impact → final premium, competitor reference if a past quote exists. Toggle "Preview without rule X" to see the what-if price (computed by the backend pricing domain, not in the browser).
8. **`/campus`**: DLF Porur visual: 10 block tiles + The Hub, each showing 10 (or 4) floor bars coloured by occupancy; overlays toggles: flood zone, EV chargers, sprinkler test overdue, rules applying. Click a tile → side sheet with tenants, policies, claims, rules.
9. **`/graph`**: full knowledge graph (rules, people, roles, documents, claims, GLM factors, buildings) with filters and search; click node → details drawer.
10. **`/inbox`** (owner): my rules needing action, orphan rules (chief actuary), escalations, notifications.
11. **`/admin/usage`**: **Usage & Metrics** (see `azure-ai-features` → Observability): tokens (input/cached/output/reasoning), cost USD and INR, calls, error rate, p50/p95 latency, TTFT for chat, by feature, by model, by day; request latency by route (FastAPI middleware); slowest traces table → **`/admin/traces/:id`** span waterfall. Banner if `model_pricing` values are empty ("Enter current Azure pricing in Settings").
12. **`/admin/users`**: identities ↔ personas/roles mapping. **`/admin/settings`**: model pricing per 1M tokens, USD→INR rate, expiring window. **Time Machine** + **Reset demo** live in the top bar for admin.
13. **Ask Chesterton** chatbot: floating launcher on every page → right-side drawer, streaming answers over SSE, citations as chips (`[D15]` → opens doc, `[R01]` → opens rule), suggested questions, per-user sessions saved in `chat_sessions/chat_messages`.

Global: collapsible left sidebar, top bar with **simulated date pill** ("Today in Chesterton: 18 Dec 2026"), notifications bell, command palette (⌘K) for rules/tenants/pages, theme toggle, user menu. Empty, loading (skeletons via Suspense/TanStack Query states) and error states (route `errorElement` + toast) everywhere.

## 5. The demo check (must work every time)
Admin opens **Time Machine** → "+14 days" (18 Dec 2026 → 1 Jan 2027) → `POST /api/admin/time-machine` updates `simulated_today` and runs the sweep:
- **R04** (expired 30 Dec, weak justification, no decision) → **lapsed**
- **R01** (expired 31 Dec, orphan, not renewed) → **lapsed**
- **R06** (critical, expired 31 Dec) → **escalated** to Meena (stays enforced)
- The response returns the list of status changes; the frontend invalidates all queries and animates each change on the dashboard (sunset toast: "R01 has lapsed: nobody stood behind it"), history + notifications written, KPIs update (hours saved, overcharge removed), Quote Workbench prices drop for affected tenants.
**Reset demo** (`POST /api/admin/reset-demo`) calls `SELECT chesterton_reset_demo();` and restores everything.

## 6. AI features (all traced and costed; see `azure-ai-features`)
1. Rule Finder (extraction) 2. Ask Chesterton (RAG + knowledge-graph context + read-only tools) 3. Justification Checker 4. Double-Charge Detector (deterministic detection + AI explanation) 5. Lighter-Rule Suggester 6. What-If Lapse summary (deterministic numbers + AI narrative) 7. Cost Report Parser.
Plus `backend/app/scripts/embed.py` (`uv run python -m app.scripts.embed`, aliased as `npm run embed`): chunk all `documents` without chunks, embed with ada-002, upsert into `document_chunks`. Embeddings for new uploaded documents are created inline (or as a FastAPI `BackgroundTask`).

## 7. Engineering rules
- Domain logic lives in **pure functions** in `backend/app/domain/*` (no DB, no AI, no `datetime.now()`; "today" is passed in) with **pytest** tests written **first**. See `testing` skill for the mandatory test list.
- Data access in `backend/app/db/*`, AI in `backend/app/ai/*`, observability in `backend/app/obs/*`, HTTP in `backend/app/api/*` (one router per area).
- Every mutating endpoint: Pydantic-validate input → `get_current_user` (effective user) + role/ownership dependency → domain function → DB write in a single transaction (`async with session.begin()`) → return the updated resource so the frontend can invalidate/patch its cache.
- Every AI call goes through the `backend/app/ai/client.py` wrapper that records a trace, spans, tokens, cost and latency. No direct SDK calls elsewhere.
- Never send secrets to the client; backend secrets live only in backend env. Never log full prompts with personal data; log feature, sizes, tokens, latency.
- Errors: backend returns RFC 7807-style JSON (`{"type","title","detail"}`); frontend shows them via sonner toasts.
- Accessibility: keyboard reachable, focus rings, aria labels, contrast AA.
- Commit after each phase with conventional commits (`feat:`, `test:`, `chore:`…). Append a short entry to `docs/AI_DEV_LOG.md` after each phase (what you were asked, what you built, what you verified).

### Repo layout
```
frontend/                 Vite + React + TS app
  src/routes/             login, dashboard, rules, rules/$id, rules/import, report, quotes, campus, graph, inbox, admin/*
  src/components/         ui (shadcn), charts, graph, campus, chat, layout
  src/lib/                api.ts (typed client), api-types.ts (generated), auth (MSAL config), format.ts, query keys
backend/
  app/main.py             FastAPI app, CORS, middleware (request timing), routers
  app/api/                auth/me, rules, reports, quotes, campus, graph, inbox, chat (SSE), upload, admin, cron
  app/domain/             PURE business logic (lifecycle, pricing, scorecard, savings, double_charge)
  app/db/                 SQLAlchemy models (match db/chesterton_neon.sql), session, queries, settings (get_today)
  app/ai/                 client wrapper, features/*, prompts/*, rag, graph_context
  app/obs/                traces, spans, llm call recording, cost calc
  app/auth/               Entra JWT validation, persona switch, role guards
  app/scripts/embed.py
  tests/                  pytest (domain/ first, then API tests with httpx AsyncClient)
e2e/                      Playwright demo-check
db/chesterton_neon.sql    schema + seed (SOURCE OF TRUTH; never drop tables from code)
```

### Commands (add these as root `package.json` scripts where sensible)
```bash
npm run dev            # runs uvicorn (backend, :8000) + vite (frontend, :5173) together
npm run build          # frontend production build (must pass before every commit to main)
npm run lint && npm run typecheck      # eslint + tsc (frontend), ruff + mypy (backend)
npm test               # vitest (frontend) + pytest (backend domain + API)
npm run test:e2e       # playwright demo check (needs both servers + DB)
npm run embed          # embed documents into document_chunks (ada-002)
npm run gen:api        # regenerate frontend API types from FastAPI OpenAPI
```

## 8. Phases (stop and show me a summary after each)
1. **Foundation**: `frontend/` (Vite + React + TS strict, Tailwind, shadcn/ui, design tokens, router, layout shell, TanStack Query, MSAL) and `backend/` (FastAPI skeleton, settings, SQLAlchemy models matching the DB, Entra JWT validation + role mapping + persona switcher, `/api/me`, CORS), `/login`, root dev script. Verify `npm run build`, backend starts and `/api/me` works with a real token.
2. **Domain + tests**: lifecycle, pricing, scorecard, hours-saved, double-charge functions in `backend/app/domain` with full pytest suite green.
3. **Core screens**: dashboard, rules register, rule detail (without AI), report, inbox, Time Machine + reset (API + UI). Demo check works without AI.
4. **AI layer**: client wrapper + observability, embed script, all 7 AI features, SSE chatbot drawer.
5. **Visual layer**: campus view, quote workbench waterfall, fence map + full graph.
6. **Admin**: usage & metrics, traces, users, settings.
7. **Hardening**: Playwright demo-check e2e, CI workflow (frontend + backend jobs), lapse-sweep scheduled workflow, error/loading states, performance pass (route code-splitting, query caching), `backend/Dockerfile`, `frontend/vercel.json` (SPA rewrites), updated `.env.example` (split into frontend `VITE_*` and backend vars), README draft (Copilot will polish), final `npm run build && npm test`.

Start with Phase 0 and Phase 1 now.
