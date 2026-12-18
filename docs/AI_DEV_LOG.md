# AI Development Log

How we built Chesterton with AI pair programming. One entry per working session.

| # | Date | Tool & model | What we asked | What the AI built | How we verified |
|---|---|---|---|---|---|
| 0 | | Claude Code (Opus) | Read CLAUDE.md + skills, plan phases | `docs/PLAN.md` | Reviewed plan as a team |
| 1 | | Claude Code (Opus) | Phase 1: foundation, auth, layout | | `npm run build`, Microsoft login works |
| 2 | | Claude Code (Opus) | Phase 2: domain + tests | | `npm test` green |
| | | GitHub Copilot (Agent mode, Claude Opus 5.5) | | | |
| | | Copilot code review | | | |
| | | Copilot coding agent (Issue #) | | | |

## Customisations we created for the AI
- `CLAUDE.md`: project memory for Claude Code
- `.claude/skills/*`: 6 skills (domain, lifecycle, pricing, AI features, UI, testing), shared by Claude Code and GitHub Copilot
- `.github/copilot-instructions.md` + path-specific `.github/instructions/*`
- `.github/prompts/*`: reusable prompt files (`/harden-tests`, `/polish-ui`, `/security-review`, `/deploy-check`, `/demo-rehearsal`, `/write-readme`)
