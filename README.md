# sms-enforcer

An event-sourced, SMS-only lead-response system for local home-service businesses (plumbers, electricians, HVAC, and similar). When a lead comes in from a missed call, a web form, or a text, the platform acknowledges the lead within seconds, drives a business-hours-aware follow-up sequence, and escalates to the owner over SMS if an obligation is ever missed. The owner runs the whole thing by texting back short commands. No app to open, no dashboard required to operate.

> Provenance: originally built in March 2026. This public repository is a fresh, cleaned version of that project, re-published from a single clean commit with dependencies, build output, and all local configuration removed (every credential is read from environment variables). The code is the original work.

## What it is and why

Home-service owners lose real revenue to slow lead response. They are on a roof or under a sink, not watching a CRM. sms-enforcer treats "respond to this lead" as a first-class, tracked obligation rather than a reminder that is easy to ignore. Every obligation is created from an event, has a deadline, and is enforced by a background engine that will not let it silently expire. If work does not happen, the system escalates through a three-step ladder and, as a last resort, forces a decision from the owner.

The design goal was correctness under real-world messiness: duplicate webhooks, retries, workers dying mid-batch, and messages arriving outside business hours. The core is an append-only event log with derived projections, idempotency keys on every write, and an outbox pattern for outbound SMS so that "we recorded it" and "we sent it" can never drift apart.

## Architecture

The system is event-sourced. Postgres is the source of truth.

**Append-only events + projections.** Every state change is an immutable row in `events`. Lead state is never mutated in place. Instead events are reduced deterministically into a derived `lead_projection` row (the state machine runs NEW to ACKED to FOLLOWUP_PENDING to COMPLETED to DONE). Projection updates are idempotent: each projection tracks `last_event_id`, and per-lead processing is serialized with a Postgres advisory lock so at-least-once delivery from the queue is safe.

**Idempotency keys everywhere.** The `events` table has a `UNIQUE (business_id, idempotency_key)` constraint and every insert is `ON CONFLICT DO NOTHING`. The same is true for the SMS outbox. A webhook that fires twice, a job that retries, or a batch that partially fails all converge to the same state instead of double-sending texts or double-booking obligations.

**Task and obligation enforcement engine.** Events generate obligations (tasks) with concrete deadlines:
- `LEAD_INGESTED` creates an `ACK_DUE` task due in 60 seconds.
- `ACK_SENT` creates three follow-up tasks: `FOLLOWUP_1_DUE` at +15 minutes, `FOLLOWUP_2_DUE` at +4 hours, `FOLLOWUP_3_DUE` at +24 hours.
- `JOB_COMPLETED` creates a `REVIEW_DUE` task at +10 minutes.

Tasks move OPEN to SATISFIED when the matching action happens, or OPEN to OVERDUE when the deadline passes. Satisfaction is driven by events (for example `ACK_SENT` satisfies `ACK_DUE`), so the engine and the log always agree.

**Monotonic three-level escalation ladder (1h / 24h / 72h).** When a task goes overdue, the owner is alerted immediately at level 1. If the obligation is still overdue 24 hours later it escalates to level 2, and at 72 hours to level 3 (final). Each task carries a monotonic `alerted_level` (0 to 3); the scanner advances at most one level per run and never re-alerts a level it has already sent. The alert copy is deterministic and action-forcing, and it includes the task reference the owner replies with.

**SMS outbox pattern.** Outbound messages are never sent inline. They are written to an `sms_outbox` table (status PENDING) inside the same transaction as the event that requested them. A Redis/RQ worker flushes the outbox, calls the SMS provider, marks rows SENT or FAILED, and appends a `*_SENT` (or `SMS_FAILED`) event. Rows are claimed with `FOR UPDATE SKIP LOCKED` so multiple workers can drain the queue without collisions.

**Self-rescheduling heartbeat.** Rather than depend on a scheduler add-on, a single `ops_heartbeat_job` runs the enforcement clock. It acquires a short Redis lock (so only one runs at a time), executes the three sub-jobs (create due messages, scan and escalate overdue tasks, flush the outbox), and then re-enqueues itself 15 seconds later with `enqueue_in`. One failing sub-job is logged and does not stall the others.

**Business-hours and timezone-aware scheduling.** Each business has its own IANA timezone. Follow-ups and review requests only send inside local business hours (08:00 to 18:00). If a task comes due outside that window, the engine reschedules it to the next open time instead of stalling it forever or sending a text at 2 a.m. Acknowledgements are the deliberate exception: the immediate ACK is sent 24/7 so a new lead always gets a fast reply.

**Twilio signature verification.** Inbound webhooks (SMS, call status, TwiML) verify the `X-Twilio-Signature` header. The canonical URL is reconstructed from `APP_BASE_URL` plus the request path rather than trusting the proxied request URL, which is important behind reverse proxies where the internal URL differs from the public HTTPS URL. Verification is skipped only when `SMS_PROVIDER=stub` for local development.

**Rate limiting, CORS, and security headers.** Public endpoints are rate limited with slowapi (for example the web-form intake at 10/minute). A middleware sets `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, and a Content-Security-Policy, and CORS is restricted to an explicit origin allowlist.

**STOP / unsubscribe handling.** Inbound texts matching STOP keywords (stop, unsubscribe, cancel, end, quit) append a `LEAD_UNSUBSCRIBED` event and set a sticky `unsubscribed` flag on the projection. Once unsubscribed, a lead stays unsubscribed, escalation is suppressed, and operator actions are disabled for that lead.

### Diagram

```mermaid
flowchart TD
    subgraph Intake
      A[Missed call / Web form / Inbound SMS]
    end
    A -->|Twilio + signature check| B[FastAPI webhooks]
    B -->|append LEAD_INGESTED| E[(events - append only)]
    B -->|enqueue| Q[Redis / RQ]

    Q --> W[Worker: process_lead]
    W -->|reduce events| P[(lead_projection)]
    W -->|create obligations| T[(tasks)]

    H[ops_heartbeat every 15s] --> TICK[enforcement tick]
    H --> SCAN[scan overdue + escalate]
    H --> FLUSH[flush outbox]

    TICK -->|queue ACK / follow-up / review| O[(sms_outbox - PENDING)]
    SCAN -->|L1 now / L2 24h / L3 72h| O
    FLUSH -->|send via Twilio| TW[Twilio]
    FLUSH -->|append *_SENT| E

    TW -->|owner replies DONE / SNOOZE| B
    B -->|resolve / reopen task| T

    WEB[Next.js dashboard] -->|Kinde-authed proxy| API[FastAPI CRM API]
    IOS[SwiftUI app] -->|Bearer JWT| API
    API --> P
    API --> T
```

Enforcement lifecycle for a single lead:

```
LEAD_INGESTED
   -> ACK_DUE (60s)  --ACK_SENT-->  SATISFIED
        -> FOLLOWUP_1_DUE (+15m)   (business hours)
        -> FOLLOWUP_2_DUE (+4h)    (business hours)
        -> FOLLOWUP_3_DUE (+24h)   (business hours)

any task past due -> OVERDUE
   -> owner alert L1 (now)
   -> owner alert L2 (+24h overdue)
   -> owner alert L3 (+72h overdue, final)

owner texts:  DONE <ref>    -> task RESOLVED
              SNOOZE <ref>  -> task reopened 24h, escalation reset

JOB_COMPLETED -> REVIEW_DUE (+10m) --REVIEW_SENT--> SATISFIED
```

## The three apps

**`apps/api` (FastAPI).** The backend and system of record. Layered into `domain/` (pure rules: obligations, business hours, the lead state machine), `services/` (event store, event processor/projection builder, task enforcer, enforcement engine, outbox sender, messaging), `routes/` (Twilio webhooks, the CRM API consumed by the web and iOS clients, an admin action, and an operator failures view), and `db/` with eight SQL migrations applied by a small runner. Uses psycopg 3 with a connection pool and Kinde JWT auth (RS256, JWKS cache, issuer and audience checks) with per-business ownership enforcement.

**`apps/worker` (Redis / RQ).** The enforcement runtime. Hosts the per-lead projection job, the enforcement tick, the overdue scan and escalation job, the outbox sender, and the self-rescheduling `ops_heartbeat_job` that ties them together on a 15-second cadence.

**`apps/web` (Next.js 14, TypeScript).** The owner dashboard, App Router with Tailwind and shadcn-style UI. Includes a Kanban board of leads by state with client-side filtering, a metrics bar (total leads, overdue tasks, SMS sent today, counts by state), a lead detail view with the full SMS thread and manual send, notes, and a "mark job complete" action, and a failures view that surfaces overdue obligations with their escalation level. All browser calls go through a server-side proxy route that injects the Kinde access token, so the browser never holds API credentials directly.

**`apps/ios` (SwiftUI).** A native client for owners on the go. Networking is an `actor`-isolated `APIClient` with typed errors and automatic 401 refresh-and-retry. Auth is OAuth2 with PKCE via `ASWebAuthenticationSession`, and tokens are stored in the Keychain (`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`). Uses the modern `@Observable` model layer with view models for the business list, lead list, and lead detail.

## Owner experience (SMS control plane)

The owner never has to log in to operate the system. When an obligation goes overdue, they get an SMS that ends with a short reference (the first 8 characters of the task id). They reply with one of two commands:

- `DONE <ref>` marks the obligation resolved. Example: `DONE a1b2c3d4`.
- `SNOOZE <ref>` reopens the task for 24 hours and resets its escalation level.

Unrecognized owner texts get a deterministic usage hint. Every owner command is recorded as an event (`OWNER_COMMAND_RECEIVED`, then `TASK_RESOLVED` or `TASK_SNOOZED`), so the control plane is fully auditable.

## Tech stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, psycopg 3 (+ pool), slowapi |
| Data | PostgreSQL (append-only events + projections), 8 SQL migrations |
| Queue / workers | Redis, RQ, self-rescheduling heartbeat |
| SMS / voice | Twilio (with a stub provider for local dev) |
| Auth | Kinde (OAuth2 / OIDC, RS256 JWT verified against JWKS) |
| Web | Next.js 14 (App Router), TypeScript, Tailwind CSS, Radix UI |
| iOS | SwiftUI, async/await, actors, Keychain, ASWebAuthenticationSession |
| Infra (local) | docker-compose (Postgres + Redis + web) |

## How it was built

This project was built with a multi-agent AI workflow using Claude Code, and that workflow is kept in the repo on purpose (see `.claude/`). It reflects how I actually work, not a hidden detail.

An **orchestrator** (`.claude/CLAUDE.md`) coordinates a roster of specialized sub-agents defined in `.claude/agents/`: a backend agent, a frontend agent, an iOS agent, an escalation "power coder" for hard architectural or security calls, and several MCP-backed helpers (Postgres, GitHub, Playwright, Context7, filesystem, and design tools). Explicit routing rules decide which agent handles a given piece of work, and an escalation path moves genuinely hard problems up to a stronger model only when needed.

Each agent keeps its own durable notes in `.claude/memory/`, and the orchestrator maintains a running project memory of decisions, patterns, and what was already fixed. That memory is why later sessions did not re-litigate settled choices (for example, that all browser API calls route through the Kinde-authenticated Next.js proxy, or that escalation levels are derived from task state rather than a separate field).

Treating agents as a team with clear responsibilities, shared memory, and a defined escalation ladder is the same discipline this product applies to lead response: make the work explicit, track it, and escalate deliberately.

## Local setup

Prerequisites: Docker, Python 3.12, and Node 18+ (for the web app).

1. **Start infrastructure** (Postgres and Redis, plus the web container if you want it):
   ```bash
   docker compose up -d db redis
   ```

2. **Configure environment.** Copy the example files and fill in placeholders as needed. For a local demo you can leave `SMS_PROVIDER=stub`, which fakes sends and requires no Twilio account.
   ```bash
   cp .env.example .env
   cp apps/web/.env.local.example apps/web/.env.local
   ```

3. **Apply migrations** (idempotent; tracked in a `schema_migrations` table):
   ```bash
   PYTHONPATH=apps/api python scripts/migrate.py
   ```

4. **(Optional) Seed demo data** (one business and ten leads across all states, using fictional 555 numbers):
   ```bash
   PYTHONPATH=apps/api python scripts/seed.py
   ```

5. **Run the API:**
   ```bash
   PYTHONPATH=apps/api uvicorn app.main:app --reload --port 8000
   ```

6. **Run the worker** (required for enforcement, escalation, and outbox sending), in a separate terminal:
   ```bash
   PYTHONPATH=apps/api python apps/worker/worker.py
   ```

7. **Kickstart the enforcement heartbeat** (enqueues the self-rescheduling clock once):
   ```bash
   PYTHONPATH=apps/api python scripts/schedule_jobs.py
   ```

8. **Run the web dashboard:**
   ```bash
   cd apps/web && npm install && npm run dev
   ```

`scripts/RUNBOOK_COMMANDS_DEMO.md` has a fuller end-to-end walkthrough, including SQL to inspect the escalation ladder and the owner acknowledgement flow.

## Repository layout

```
apps/
  api/        FastAPI service: domain/, services/, routes/, db/migrations/
  worker/     RQ worker + enforcement heartbeat jobs
  web/        Next.js 14 owner dashboard (TypeScript, Tailwind)
  ios/        SwiftUI client (actor networking, Keychain, OAuth2 PKCE)
scripts/      migrations runner, seed data, demo runbook, RQ helpers
.claude/      multi-agent orchestration: orchestrator, agents, memory
docker-compose.yml
```

## Notes and status

- This is a v1 focused on the enforcement core and the operator surfaces. It is not a production deployment.
- Postgres is the single source of truth. Outbound SMS uses the outbox table, and workers send and then emit events, so recorded state and delivered state stay consistent.
- No secrets are committed. All credentials come from environment variables; the example files contain placeholders only.
