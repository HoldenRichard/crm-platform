# CRM Platform Demo Runbook

## 0) Start infra
docker compose up -d db redis

## 1) Apply migrations
PYTHONPATH=apps/api python3 scripts/migrate.py

## 2) Ensure .env uses stub SMS provider (recommended for demo)
SMS_PROVIDER=stub

## 3) Run API
PYTHONPATH=apps/api uvicorn app.main:app --reload --port 8000

## 4) Run worker (required for enforcement + escalation + outbox send)
PYTHONPATH=.:apps/api python3 apps/worker/worker.py

## 5) Kickstart ops heartbeat (required for periodic enforcement + escalation)
PYTHONPATH=apps/api python3 scripts/schedule_jobs.py

## 6) Run deterministic happy path demo (no RQ required)
PYTHONPATH=.:apps/api python3 scripts/demo_happy_path.py

## 7) Verify escalation ladder state (DB)
psql "$DATABASE_URL" -c "
SELECT
  left(id::text, 8) AS ref,
  task_type,
  status,
  alerted_level,
  overdue_at,
  last_alerted_at
FROM tasks
WHERE status='OVERDUE'
ORDER BY overdue_at ASC
LIMIT 20;"

## 8) Verify alerts were queued (outbox)
psql "$DATABASE_URL" -c "
SELECT created_at, to_phone, purpose, left(body, 200) AS preview
FROM sms_outbox
WHERE purpose LIKE 'ALERT_%'
ORDER BY created_at DESC
LIMIT 20;"

## 9) Owner acknowledgement test (SMS-only control plane)
# 9a) Pick a ref
psql "$DATABASE_URL" -c "
SELECT left(id::text, 8) AS ref, task_type, status, alerted_level
FROM tasks
WHERE status='OVERDUE'
ORDER BY overdue_at ASC
LIMIT 5;"

# 9b) Reply from OWNER PHONE to the Twilio number:
# DONE <ref>
# or
# SNOOZE <ref>

# 9c) Verify DONE resolved the task
psql "$DATABASE_URL" -c "
SELECT left(id::text, 8) AS ref, status, resolved_reason, resolved_at
FROM tasks
WHERE left(id::text, 8) = '<REF_HERE>';"

# 9d) Verify SNOOZE reset escalation + reopened task
psql "$DATABASE_URL" -c "
SELECT left(id::text, 8) AS ref, status, due_at, snoozed_until, overdue_at, alerted_level
FROM tasks
WHERE left(id::text, 8) = '<REF_HERE>';"

# 9e) Verify audit events exist
psql "$DATABASE_URL" -c "
SELECT id, event_type, idempotency_key, payload
FROM events
WHERE event_type IN ('OWNER_COMMAND_RECEIVED','TASK_RESOLVED','TASK_SNOOZED')
ORDER BY id DESC
LIMIT 20;"

## 10) (Optional) Clear old failed jobs in Redis
PYTHONPATH=.:apps/api python3 scripts/rq_cleanup.py
