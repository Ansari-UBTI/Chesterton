# Chesterton

> *Every rule is a fence. Find out why it's there, or let it go.*

Every pricing rule at Shield General Insurance (made-up) has an owner, a reason and an expiry date. It lapses
unless its owner justifies it in time. **All data is fictional demo data.**

| Folder | What | Stack |
|---|---|---|
| `frontend/` | Single-page app | React + Vite + TypeScript, Tailwind, TanStack Query, MSAL |
| `backend/` | API | Python 3.12, FastAPI, SQLAlchemy (async) + asyncpg |
| `db/chesterton_neon.sql` | Schema + seed data (source of truth) | Neon Postgres + pgvector |
| `docs/` | Plan, AI dev log, demo script | |

## Prerequisites
- Node.js 20+ and npm
- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- A Neon database (pooled connection string)

## Seed the database (once)
Load `db/chesterton_neon.sql` (schema + demo data) into Neon, either:
- in the Neon **SQL Editor** (paste the whole file, Run; the "does not exist, skipping" notices are harmless), or
- from the backend, if the editor stops part-way:
  ```powershell
  cd backend
  uv run python -m app.scripts.seed          # refuses if data already exists; --force drops and re-seeds
  ```
Expected: users 10, buildings 11, tenants 52, rules 13, quotes 145, policies 59, claims 80, cost_reports 150, documents 15.
`/api/health` reports `"database":"unseeded"` until this is done.

The API applies the additive migrations in `backend/app/db/migrations/` at startup (they never drop tables).
To apply them by hand: `cd backend; uv run python -m app.db.migrate`.

## Run locally
Each folder is self-contained. Use two terminals.

### 1. Backend (terminal 1)
```powershell
cd backend
uv sync
copy .env.example .env        # first time only, then fill in your values
uv run uvicorn app.main:app --reload --port 8000
```
`backend/.env` holds every secret and setting: the **pooled** Neon `DATABASE_URL`, Microsoft Entra IDs, `ADMIN_EMAILS`,
Azure OpenAI keys. It is gitignored. Keep its keys in sync with `backend/.env.example` (same keys, placeholder values).

Check it: http://localhost:8000/api/health should show `"database":"ok"`. API docs: http://localhost:8000/api/docs

### 2. Frontend (terminal 2)
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173 and sign in with Microsoft. Vite forwards `/api` to the backend on port 8000.

The frontend's only setting is `VITE_API_BASE_URL`. It is empty by default, so `npm run dev` uses your local backend;
`frontend/.env.production` holds the deployed API for `npm run build` and Vercel. `frontend/.env.example` is the template
for an optional, uncommitted `frontend/.env`.
Neither holds secrets: Microsoft sign-in settings come from the backend at startup (`GET /api/auth/config`).

## Checks
| | Frontend (`cd frontend`) | Backend (`cd backend`) |
|---|---|---|
| Lint | `npm run lint` | `uv run ruff check app tests` |
| Types | `npm run typecheck` | `uv run mypy` |
| Tests | `npm test` | `uv run pytest` |
| Build | `npm run build` | |

After changing backend request/response models, regenerate the frontend API types: `cd frontend; npm run gen:api`.

## Microsoft sign-in (Entra ID)
Chesterton works with an existing app registration as long as it has a **Single-page application** platform with
redirect URI `http://localhost:5173` (add your Vercel URL later). No client secret and no "Expose an API" needed.

In `backend/.env`:
- `ENTRA_TENANT_ID` (Directory ID) and `ENTRA_API_CLIENT_ID` (Application/client ID)
- `ENTRA_AUTH_MODE=id_token` (default): the SPA signs in with OpenID scopes and sends its Microsoft-signed ID token;
  the backend checks signature, tenant, issuer, audience (= client ID) and expiry.
- `ENTRA_REDIRECT_PATH=/` (default): must match the registered redirect URI (`<origin><path>`).

Stricter option for production: on the registration, **Expose an API** with scope `access_as_user`, then set
`ENTRA_AUTH_MODE=access_token`. The SPA then requests a real access token for the API and the backend also checks `scp`.

## Deploy to Vercel
The repo is **two Vercel projects**. Deploying the repo root fails with `FASTAPI_ENTRYPOINT_NOT_FOUND`.

| Project | Root Directory | Environment variables |
|---|---|---|
| API | `backend` | Everything in `backend/.env.example`, with `APP_ENV=production`, `E2E_TEST_MODE=false`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, `CORS_ORIGINS=https://<web project>.vercel.app` |
| Web | `frontend` | None needed: `frontend/.env.production` holds the API address. Setting `VITE_API_BASE_URL` in Vercel overrides it. |

Deploy the API first, then the web project. Then add `https://<web project>.vercel.app/` as a Single-page application
redirect URI in Entra. For the daily lapse sweep, add the repository secrets `API_URL` and `CRON_SECRET`.

## Roles and access
| Role | Can do |
|---|---|
| staff | View everything, report rule costs, use the quote workbench and chatbot, request revival |
| owner | Staff + justify / renew / lighten / let lapse their own rules, Rule Finder |
| admin | **Everything**, plus Usage & Metrics, users, settings, Time Machine and Reset demo |

- Emails listed in `ADMIN_EMAILS` (comma-separated) become **Platform Admin** on first sign-in.
- Any other Microsoft account becomes a new **staff** user on first sign-in.
- Admins assign roles to emails in **Admin → Users & roles**.
- Only real people sign in. The seeded demo people (Priya, Arjun, Meena…) remain as the history behind the sample rules,
  quotes and cost reports, but can't sign in and aren't offered as owners. Give each rule a real owner from its
  **Reassign owner** card.
- Chief Actuary alerts (orphaned and escalated rules) go to whoever has the Chief Actuary job, or to the admins
  when nobody does.
