-- 001: notification reminders (Phase 3). Additive and idempotent: safe to run on every start.
-- Reminders at 14, 7 and 1 day(s) before expiry, plus lapsed / escalated / orphaned events, are deduplicated by key
-- so the Time Machine, the daily cron and Reset demo never send the same notification twice.
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS dedupe_key TEXT;
ALTER TABLE notifications ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS ux_notifications_dedupe_key ON notifications (dedupe_key) WHERE dedupe_key IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications (user_id, is_read, created_on DESC);
