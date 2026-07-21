CREATE TABLE sms_templates (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL,  -- 'ACK', 'FOLLOWUP', 'REVIEW'
  body TEXT NOT NULL CHECK (char_length(body) <= 1600),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (business_id, purpose)
);
