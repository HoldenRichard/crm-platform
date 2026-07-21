-- Speeds up failure-first queries and lead timelines.

CREATE INDEX IF NOT EXISTS idx_tasks_business_status_due
  ON tasks (business_id, status, due_at);

CREATE INDEX IF NOT EXISTS idx_tasks_lead_created
  ON tasks (lead_id, created_at);

CREATE INDEX IF NOT EXISTS idx_events_lead_id_id
  ON events (lead_id, id);

CREATE INDEX IF NOT EXISTS idx_lead_projection_lead_id
  ON lead_projection (lead_id);
