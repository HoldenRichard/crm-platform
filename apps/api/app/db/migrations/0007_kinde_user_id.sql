BEGIN;
ALTER TABLE businesses ADD COLUMN IF NOT EXISTS kinde_user_id TEXT;
CREATE INDEX IF NOT EXISTS businesses_kinde_user_id_idx ON businesses(kinde_user_id);
COMMIT;
