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
- A Neon database seeded by running `db/chesterton_neon.sql` in the Neon SQL Editor

## Run locally
Each folder is self-contained. Use two terminals.

### 1. Backend (terminal 1)
```powershell
cd backend
uv sync
copy .env.example .env        # first time only, then edit .env
uv run uvicorn app.main:app --reload --port 8000
```
Set at least `DATABASE_URL` in `backend/.env` to your **pooled** Neon connection string.
Until Microsoft sign-in is configured, also set `E2E_TEST_MODE=true` to use the dev persona sign-in.

Check it: http://localhost:8000/api/health should show `"database":"ok"`. API docs: http://localhost:8000/api/docs

### 2. Frontend (terminal 2)
```powershell
cd frontend
npm install
copy .env.example .env.local  # first time only, then edit .env.local
npm run dev
```
Open http://localhost:5173. Vite forwards `/api` to the backend on port 8000.
With `VITE_E2E_TEST_MODE=true` the login page shows "Local dev sign-in" personas.

## Checks
| | Frontend (`cd frontend`) | Backend (`cd backend`) |
|---|---|---|
| Lint | `npm run lint` | `uv run ruff check app tests` |
| Types | `npm run typecheck` | `uv run mypy` |
| Tests | `npm test` | `uv run pytest` |
| Build | `npm run build` | |

After changing backend request/response models, regenerate the frontend API types: `cd frontend; npm run gen:api`.

## Microsoft sign-in (Entra ID)
- **API app registration**: expose the scope `access_as_user`. Put its tenant ID and client ID in `backend/.env`
  (`ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`).
- **SPA app registration**: platform *Single-page application*, redirect URI `http://localhost:5173/login`
  (plus your Vercel URL later). Put its IDs and `api://<API client ID>/access_as_user` in `frontend/.env.local`.
- Emails in `ADMIN_EMAILS` become Platform Admin (U10) on first sign-in; others get a new staff user.
