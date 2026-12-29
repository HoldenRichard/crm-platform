-- 0009_outbox_retry.sql
-- Failed texts wait longer after each try, and stop after a fixed number of tries.
ALTER TABLE sms_outbox
  ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS next_attempt_at TIMESTAMPTZ;
