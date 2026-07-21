# backend-agent Memory

## Patterns & Conventions

### sms-enforcer stack
- Python 3.11 / FastAPI, psycopg v3 (NOT psycopg2), Pydantic v2, Redis + RQ, Kinde JWT auth.
- All DB access via `get_conn()` context manager in `apps/api/app/db/session.py`.
- Routes are in `apps/api/app/routes/`. Do NOT touch `apps/web/`.

### Connection pooling pattern (psycopg-pool)
- `ConnectionPool` from `psycopg_pool` (sync pool, wraps psycopg3 sync connections).
- Pool is module-level (`_pool`), initialised in `init_pool()`, called from FastAPI lifespan.
- `get_conn()` uses `_pool.connection()` as the context manager — psycopg_pool handles
  returning the connection to the pool on exit, including on exception.
- Pool config: `min_size=2`, `max_size=10`, `timeout=30`, `kwargs={"autocommit": False, "connect_timeout": 10}`.

### Rate limiting pattern (slowapi)
- `Limiter(key_func=get_remote_address, headers_enabled=True)` at module level in `main.py`.
- Attach to `app.state.limiter` and register `RateLimitExceeded` exception handler.
- In route files import a local `Limiter(key_func=get_remote_address)` and apply
  `@limiter.limit("N/period")` — slowapi resolves from `request.app.state` at runtime.
- `get_remote_address` from `slowapi.util` honours `X-Forwarded-For` automatically.

### Pydantic v2 field validators
- Use `@field_validator("field_name")` + `@classmethod`.
- For optional fields guard with `if v is None: return v` before doing work.
- Timezone validation: `ZoneInfo(v)` raises `ZoneInfoNotFoundError` or `KeyError` on bad input.
  Import both from `zoneinfo` (`ZoneInfo`, `ZoneInfoNotFoundError`).

### ManualSMS dispatch
- Always call `OutboxSender.send_one(outbox_id)` rather than `send_batch(limit=1)` when
  the caller holds a specific outbox row ID. `send_batch` picks up the oldest PENDING row
  (ORDER BY created_at ASC) which could be a different message.
- `send_one` uses `FOR UPDATE SKIP LOCKED` on the specific row — safe under concurrency.

### outbox_sender purpose -> event_type mapping
- Use `_PURPOSE_TO_EVENT_TYPE` dict rather than chained `str.replace()`.
- Chained replace is fragile: `"FOLLOWUP_10".replace("_1", "") -> "FOLLOWUP_0"`.

## Project-Specific Notes

### pyproject.toml location
- `<repo-root>/pyproject.toml`
- Added `psycopg-pool>=3.2` and `slowapi>=0.1.9` in the 2026-04-02 backend fix session.

### Key files
- `db/session.py` — pool init/close/get_conn
- `main.py` — lifespan, limiter, middleware, router wiring
- `routes/crm.py` — BusinessCreate/Update models, manual SMS send
- `routes/failures_ui.py` — paginated failures endpoint
- `routes/webhooks.py` — webform (rate limited), inbound SMS
- `services/outbox_sender.py` — send_one + send_batch

## What Worked
- Removing the client-supplied `id` from `BusinessCreate` is a pure deletion — no migration
  needed because `uuid4()` was already the fallback.
- `psycopg_pool.ConnectionPool` with `kwargs=` is the correct way to pass psycopg3
  connection parameters; do not use `connect_kwargs`.
- Pydantic v2 validators on `Optional[str]` fields: guard `if v is None: return v` first,
  otherwise Pydantic may pass `None` and the validator raises unexpectedly.

## What Failed
<!-- Things to avoid -->

## Unused Sessions
<!-- Log sessions where this agent was not called and why -->
