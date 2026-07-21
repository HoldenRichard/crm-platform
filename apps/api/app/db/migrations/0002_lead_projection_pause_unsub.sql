-- 0002_lead_projection_pause_unsub.sql

ALTER TABLE lead_projection
  ADD COLUMN IF NOT EXISTS paused_until TIMESTAMPTZ;

ALTER TABLE lead_projection
  ADD COLUMN IF NOT EXISTS unsubscribed BOOLEAN NOT NULL DEFAULT FALSE;

-- Helpful index for enforcement lookups (optional but cheap)
CREATE INDEX IF NOT EXISTS idx_lead_projection_business_state
  ON lead_projection (business_id, state);
