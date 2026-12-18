# PROMPT 2: GitHub Copilot phase (after Claude Code builds the base)

Use **VS Code → Copilot Chat → Agent mode**, model **Claude Opus 5.5**. Copilot automatically reads `.github/copilot-instructions.md`, `.github/instructions/*`, and the skills in `.claude/skills/`. Keep a line in `docs/AI_DEV_LOG.md` for every task so the "Copilot use" score is easy for judges to see.

## A. Reusable prompt files (type `/` in Copilot Chat)
| Run | When |
|---|---|
| `/harden-tests` | after each feature, and before submission |
| `/polish-ui` dashboard, rules/[id], login, campus, quotes | before demo |
| `/security-review` | before deploy |
| `/deploy-check` | before first Vercel deploy |
| `/demo-rehearsal` | day before and morning of demo |
| `/write-readme` | last, once the app is final |

## B. Copilot Agent-mode tasks (paste one at a time)

**1. Persona onboarding tour**
> Add a first-login guided tour (3–4 steps, dismissible, stored per user) that differs for staff, process owners and admin, explaining the screens they will use. Follow ui-design-system. Add tests for the "show once" logic.

**2. Weekly owner digest**
> On `/inbox`, add an "Owner digest" card: my rules expiring in 30 days, weak-graded renewals, cost reported this week, one AI-generated sentence summarising priorities (via `generateObject`, feature `owner_digest`, traced). Numbers from SQL, not the model.

**3. Export**
> Add "Export register" (CSV) on `/rules` and "Export scorecard" (PDF via a print stylesheet) on `/rules/[id]`. Respect filters.

**4. Accessibility pass**
> Run an accessibility audit of all pages (labels, contrast, keyboard paths through Justify & decide, Time Machine and chat). Fix and list changes.

**5. Performance pass**
> Find slow pages using `request_logs` p95 on `/admin/usage`. Add indexes or caching (`unstable_cache` with tags revalidated on rule changes) where it helps. Report before/after numbers.

## C. Copilot on GitHub (shows broad Copilot use)
1. **Copilot code review**: open every feature as a PR and request Copilot as reviewer; apply or reply to its comments.
2. **Copilot coding agent**: create 2–3 small GitHub Issues (e.g. "Add tooltip glossary for insurance terms", "Empty state illustration for Inbox", "Add `formatINR` tests for crore/lakh edge cases") and assign them to Copilot. Review and merge its PRs.
3. **Copilot in the CLI / commit messages**: use Copilot to draft commit and PR descriptions.

## D. Final checklist before submission
- [ ] Live Vercel link works with Microsoft login (all teammates mapped in `auth_identities`)
- [ ] Demo check: Time Machine +14 days → R01 & R04 lapse, R06 escalates; Reset demo restores
- [ ] `npm test` green; CI badge green
- [ ] Usage & Metrics shows real tokens/cost (pricing entered in Admin → Settings)
- [ ] `npm run embed` done on production DB; Ask Chesterton answers with citations
- [ ] README complete with live link, screenshots, Copilot usage section
