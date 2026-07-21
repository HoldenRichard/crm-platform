-- 0004_task_alerted_at.sql
ALTER TABLE tasks
  ADD COLUMN IF NOT EXISTS alerted_at TIMESTAMPTZ NULL;

-- Useful index for scanning overdue/unalerted tasks fast
CREATE INDEX IF NOT EXISTS idx_tasks_overdue_unalerted
  ON tasks (business_id, status, alerted_at, due_at)
  WHERE status = 'OVERDUE';
