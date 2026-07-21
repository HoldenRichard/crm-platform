-- 0005_task_escalation_ladder.sql
-- Adds escalation ladder state to tasks:
--   overdue_at: anchor for elapsed-overdue computation
--   alerted_level: monotonic level (0..3)
--   last_alerted_at: last escalation emission timestamp

ALTER TABLE tasks
  ADD COLUMN IF NOT EXISTS overdue_at TIMESTAMPTZ NULL,
  ADD COLUMN IF NOT EXISTS alerted_level SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS last_alerted_at TIMESTAMPTZ NULL;

-- Deterministic backfill for existing overdue tasks.
UPDATE tasks
SET overdue_at = COALESCE(overdue_at, due_at, created_at)
WHERE status = 'OVERDUE' AND overdue_at IS NULL;

-- If legacy alerted_at exists, treat it as L1 already sent.
UPDATE tasks
SET alerted_level = GREATEST(alerted_level, 1),
    last_alerted_at = COALESCE(last_alerted_at, alerted_at)
WHERE alerted_at IS NOT NULL AND alerted_level = 0;

-- Performance: partial index for escalation selection.
CREATE INDEX IF NOT EXISTS idx_tasks_overdue_escalation
  ON tasks (status, overdue_at, alerted_level)
  WHERE status = 'OVERDUE';
