---
description: Audit and extend automated tests for the main rules
---
Read `.claude/skills/testing`. Compare the mandatory test list with the tests that exist. Add every missing test, fix flaky ones, and make sure the demo-check test (2026-12-18 → 2027-01-01) exists in both Vitest and Playwright. Run `npm test` and report: tests added, coverage on `src/lib/domain`, anything that failed and why. Do not change domain behaviour to make a test pass unless the skill says the behaviour is wrong.
