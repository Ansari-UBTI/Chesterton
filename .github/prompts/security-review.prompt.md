---
description: Security and permission review before deploy
---
Review all Server Actions and route handlers: zod validation, server-side role checks on the effective (persona-switched) user, admin-only routes (`/admin/*`, Time Machine, reset, pricing), cron secret check, no secrets in client bundles, persona switch only when `DEMO_MODE=true` and real role is admin, e2e login bypass impossible in production, AI input size limits, no PII in logs. Fix issues and list them.
