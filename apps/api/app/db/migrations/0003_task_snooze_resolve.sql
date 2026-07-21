BEGIN;

ALTER TABLE tasks
  ADD COLUMN IF NOT EXISTS snoozed_until TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS resolved_reason TEXT;

-- Optional: small indexes for ops queries (safe, but not required)
CREATE INDEX IF NOT EXISTS tasks_overdue_business_idx
  ON tasks (business_id, status, due_at);

CREATE INDEX IF NOT EXISTS tasks_lead_status_idx
  ON tasks (lead_id, status);

COMMIT;
