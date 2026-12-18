# Chesterton: Setup guide (do this in order)

## 1. GitHub repo
1. Create repo `chesterton` (private until submission if you prefer).
2. Copy **everything in this kit** to the repo root (including hidden folders `.claude/` and `.github/`). Commit: `chore: add AI context, skills and seed data`.

## 2. Neon (database + vector store)
1. neon.com → New project (latest Postgres) → region closest to your Vercel region.
2. **SQL Editor** → paste the whole of `db/chesterton_neon.sql` → **Run**. The last query prints row counts (users 10, buildings 11, tenants 52, rules 13, quotes 145, policies 59, claims 80, cost_reports 150, documents 15).
3. Yes, Neon is both your **storage and vector DB**: the script enables `pgvector` and creates `document_chunks.embedding vector(1536)` (ada-002 size). Embeddings are filled later by `npm run embed`.
4. Copy the **pooled** connection string → `DATABASE_URL`.
5. Map your team's real Microsoft emails to personas (bottom of the SQL file, `auth_identities` insert). Example: you → U10 (admin), teammate → U05 (Arjun, owner), teammate → U01 (Priya, staff).

## 3. Microsoft Entra ID (login)
1. Azure portal → Microsoft Entra ID → App registrations → **New registration**. Name `Chesterton`, *Accounts in this organizational directory only*.
2. Redirect URI (Web): `http://localhost:3000/api/auth/callback/microsoft-entra-id`. Add the Vercel one later: `https://<your-app>.vercel.app/api/auth/callback/microsoft-entra-id`.
3. Certificates & secrets → New client secret → copy the **Value**.
4. Copy Application (client) ID and Directory (tenant) ID into `.env.local` (see `.env.example`). Generate `AUTH_SECRET` with `npx auth secret`.
5. Confirm the callback path against the current Auth.js docs when Claude Code sets up auth.

## 4. Azure OpenAI
1. Microsoft Foundry → deploy **gpt-6-sol** and **text-embedding-ada-002** (check region availability for both).
2. Copy endpoint, key and **deployment names** into `.env.local`.
3. After the app runs: Admin → Settings → enter current prices per 1M tokens from the Azure pricing page, and the USD→INR rate. Until then, tokens and latency show but cost shows "pricing not set".

## 5. Build with Claude Code
1. Open the repo folder in a terminal → `claude` → `/model` → choose Opus.
2. Paste **`PROMPT_1_CLAUDE_CODE.md`** (the part below the line). Let it work **phase by phase**; review and commit after each phase.
3. After Phase 4: `npm run embed`.

## 6. Continue with GitHub Copilot
Follow **`PROMPT_2_GITHUB_COPILOT.md`** (agent mode with Claude Opus 5.5, prompt files, code review, coding agent).

## 7. Deploy to Vercel
1. vercel.com → Import the GitHub repo → add all env vars from `.env.local` (set `DEMO_MODE=true`, `E2E_TEST_MODE=false`).
2. Deploy → add the production redirect URI in Entra → redeploy.
3. Run `npm run embed` against the production `DATABASE_URL` (same Neon DB is fine).
4. Rehearse with `docs/DEMO_SCRIPT.md`. Use **Reset demo** before every run.

## What's in this kit
| Path | Purpose |
|---|---|
| `PROMPT_1_CLAUDE_CODE.md` | Master build prompt for Claude Code |
| `PROMPT_2_GITHUB_COPILOT.md` | Copilot phase: tasks, prompt files, code review, coding agent |
| `CLAUDE.md` | Project memory for Claude Code |
| `.claude/skills/*/SKILL.md` | 6 skills, read by both Claude Code and GitHub Copilot |
| `.github/copilot-instructions.md`, `.github/instructions/*` | Copilot custom instructions |
| `.github/prompts/*.prompt.md` | Reusable Copilot prompt files |
| `db/chesterton_neon.sql` | Schema + mock data + pgvector + reset function |
| `demo/rule_finder_demo_memo.txt` | Memo to upload live in the demo |
| `docs/DEMO_SCRIPT.md`, `docs/AI_DEV_LOG.md` | Demo flow and AI usage log |
| `.env.example` | All environment variables |
