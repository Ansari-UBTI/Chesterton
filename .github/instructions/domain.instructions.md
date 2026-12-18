---
applyTo: "src/lib/domain/**"
---
Pure functions only: no imports from db, ai, next or React. Every exported function takes `today` explicitly when time matters. Add or update a Vitest test in the same folder for every behaviour change, named as a business sentence. Follow `.claude/skills/rule-lifecycle` and `.claude/skills/pricing-engine`.
