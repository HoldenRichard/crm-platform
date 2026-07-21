BEGIN;

CREATE TABLE businesses (
  id              UUID PRIMARY KEY,
  name            TEXT NOT NULL,
  owner_phone     TEXT NOT NULL,
  timezone        TEXT NOT NULL DEFAULT 'America/New_York',
  sms_number      TEXT NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE leads (
  id              UUID PRIMARY KEY,
  business_id     UUID NOT NULL REFERENCES businesses(id),
  primary_phone   TEXT NOT NULL,
  name            TEXT,
  source          TEXT NOT NULL, -- missed_call | answered_call | inbound_sms | web_form
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX leads_business_id_idx ON leads(business_id);

CREATE TABLE events (
  id              BIGSERIAL PRIMARY KEY,
  business_id     UUID NOT NULL REFERENCES businesses(id),
  lead_id         UUID NOT NULL REFERENCES leads(id),
  event_type      TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (business_id, idempotency_key)
);
CREATE INDEX events_lead_id_id_idx ON events(lead_id, id);
CREATE INDEX events_type_idx ON events(event_type);

CREATE TABLE lead_projection (
  lead_id         UUID PRIMARY KEY REFERENCES leads(id),
  business_id     UUID NOT NULL REFERENCES businesses(id),
  state           TEXT NOT NULL,
  last_event_id   BIGINT NOT NULL DEFAULT 0,
  acknowledged_at TIMESTAMPTZ,
  last_touch_at   TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  review_sent_at  TIMESTAMPTZ,
  paused_until    TIMESTAMPTZ, -- used when lead replies
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX lead_projection_business_state_idx ON lead_projection(business_id, state);

CREATE TABLE tasks (
  id              UUID PRIMARY KEY,
  business_id     UUID NOT NULL REFERENCES businesses(id),
  lead_id         UUID NOT NULL REFERENCES leads(id),
  task_type       TEXT NOT NULL, -- ACK_DUE | FOLLOWUP_1_DUE | FOLLOWUP_2_DUE | FOLLOWUP_3_DUE | REVIEW_DUE | ALERT
  due_at          TIMESTAMPTZ NOT NULL,
  status          TEXT NOT NULL, -- OPEN | SATISFIED | OVERDUE
  satisfied_by_event_id BIGINT,
  created_by_event_id   BIGINT NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX tasks_open_due_idx ON tasks(status, due_at);
CREATE INDEX tasks_lead_idx ON tasks(lead_id);

CREATE TABLE sms_outbox (
  id              UUID PRIMARY KEY,
  business_id     UUID NOT NULL REFERENCES businesses(id),
  lead_id         UUID REFERENCES leads(id),
  to_phone        TEXT NOT NULL,
  body            TEXT NOT NULL,
  purpose         TEXT NOT NULL, -- ACK | FOLLOWUP_1 | FOLLOWUP_2 | FOLLOWUP_3 | REVIEW | ALERT
  idempotency_key TEXT NOT NULL,
  status          TEXT NOT NULL, -- PENDING | SENT | FAILED
  provider_msg_id TEXT,
  last_error      TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  sent_at         TIMESTAMPTZ,
  UNIQUE (business_id, idempotency_key)
);
CREATE INDEX sms_outbox_pending_idx ON sms_outbox(status, created_at);

COMMIT;
