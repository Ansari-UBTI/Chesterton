# AI Development Log

How we built Chesterton with AI pair programming. One entry per working session.

| # | Date | Tool & model | What we asked | What the AI built | How we verified |
|---|---|---|---|---|---|
| 0 | 2026-12-18 | Claude Code (Opus 5.5) | Read CLAUDE.md, the 6 skills and `db/chesterton_neon.sql`; plan phases for the React + Vite / FastAPI stack | `docs/PLAN.md` (phases, checklist, stack decisions: TS 6.0 for typescript-eslint, dev/E2E test login, PGlite local DB) | Reviewed plan |
| 1 | 2026-12-18 | Claude Code (Opus 5.5) | Phase 1: foundation, auth, layout | FastAPI backend (settings, SQLAlchemy models for every table, Entra JWT validation with cached JWKS, `get_current_user` real→effective user, role guards, signed persona cookie, `/api/me`, `/api/settings/today`, `/api/session/view-as`, RFC 7807 errors, request-timing logs). React 19 + Vite 8 SPA (Tailwind v4 Dusk tokens, shadcn-style UI, React Router lazy routes + guards, TanStack Query, typed OpenAPI client, MSAL redirect flow), app shell, `/login`. | `npm run lint/typecheck/test/build` green (12 pytest incl. RS256 token checks, 9 Vitest); `/api/me`, persona switch, role gate checked in the browser with dev sign-in against the local DB. **Not yet verified with a real Entra token (needs real env values).** |
| 1b | 2026-12-18 | Claude Code (Opus 5.5) | Restructure: run frontend and backend from their own folders; Neon only, no local DB | Removed root `package.json` and the PGlite local DB script; backend reads only `backend/.env`; `gen:api` moved into `frontend/`; README with run steps | Frontend lint/typecheck/test/build and backend ruff/mypy/pytest green; each folder starts on its own |
| 1c | 2026-12-18 | Claude Code (Opus 5.5) | Sign-in config only in the backend, single frontend `.env`, no mock personas on login, clearer fence art | `GET /api/auth/config` (public IDs); MSAL configured at runtime from it; dev sign-in UI removed; `frontend/.env` committed with only `VITE_API_BASE_URL`; redrawn sunset fence; README roles + Entra setup | 15 pytest, 9 Vitest, lint/typecheck/build green; login page checked in the browser against the real backend config |
| 1d | 2026-12-18 | Claude Code (Opus 5.5) | Fix AADSTS500011: reuse the existing (UBTI AI Atlas) app registration as is | `ENTRA_AUTH_MODE=id_token` (default): SPA signs in with OpenID scopes, backend validates the ID token (aud = client ID, v2 issuer, tenant, expiry); `access_token` mode kept; redirect path from backend | 22 pytest (incl. ID-token accept/reject), 9 Vitest, lint/typecheck/build green; Microsoft authorize page loads without error for redirect `http://localhost:5173/` |
| 1e | 2026-12-18 | Claude Code (Opus 5.5) | First real Microsoft sign-in failed: FK error, U10 missing | Diagnosed a half-run seed in Neon (12 empty tables); added `app.scripts.seed` (runs `db/chesterton_neon.sql`, refuses if data exists unless `--force`) and seeded Neon; clear 503 "Database not seeded" instead of a 500; `/api/health` reports `unseeded` | Neon row counts match the SQL file; health `database: ok`, `auth: entra`; 22 pytest, ruff, mypy green |
| 2 | 2026-12-18 | Claude Code (Opus 5.5) | Phase 2: pure business rules + tests (statuses from simulated today; owner/reason/expiry required; owner-only justify/renew before expiry; standard lapse vs critical escalate; orphans → Chief Actuary; restore with reason; lapsed rules excluded from price; hours saved + overcharge removed) | `backend/app/domain/` (lifecycle, notifications, pricing, double_charge, scorecard, savings) as framework-free functions taking `today`; typed seed fixtures | 91 new pytest cases incl. 14-day / expiry-day / day-after boundaries, idempotent sweep and the demo check (R01+R04 lapse, R06 escalates); ruff + mypy strict green; frontend lint/build/test green |
| | | GitHub Copilot (Agent mode, Claude Opus 5.5) | | | |
| | | Copilot code review | | | |
| | | Copilot coding agent (Issue #) | | | |

## Customisations we created for the AI
- `CLAUDE.md`: project memory for Claude Code
- `.claude/skills/*`: 6 skills (domain, lifecycle, pricing, AI features, UI, testing), shared by Claude Code and GitHub Copilot
- `.github/copilot-instructions.md` + path-specific `.github/instructions/*`
- `.github/prompts/*`: reusable prompt files (`/harden-tests`, `/polish-ui`, `/security-review`, `/deploy-check`, `/demo-rehearsal`, `/write-readme`)
