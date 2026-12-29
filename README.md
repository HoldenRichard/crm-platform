# CRM Platform

A texting CRM for home-service businesses such as plumbers, electricians and HVAC companies. When a lead calls, texts or fills out a web form, the platform texts them back, sends follow-ups during business hours, and alerts the owner by text when something is overdue. The owner manages leads from a web dashboard.

I built it in March 2026. In December 2026 I fixed bugs in the follow-up, opt-out and sending code and added the tests and CI. It is not running in production.

![Leads dashboard: a board of leads by state with totals at the top](docs/leads-dashboard.png)

![One lead's texts, paused follow-ups and activity timeline](docs/lead-timeline.png)

Both screenshots show made-up demo data. No real texts were sent.

## How it works

1. A missed call, text or web form creates a lead and a task to text them back. The first text is due after 60 seconds and goes out at any hour.
2. Once it is sent, three follow-ups are scheduled: 15 minutes, 4 hours and 24 hours later. They only go out from 8:00 to 18:00 in the business's own timezone, and at least 3 hours apart.
3. If the lead replies, follow-ups pause for 48 hours. If they text STOP, all texts to them end.
4. When the owner marks the job complete, the remaining follow-ups are cancelled and a review request is scheduled for 10 minutes later.
5. If a task passes its deadline, the owner gets a text right away, another after 24 hours, and a last one after 72 hours.

```mermaid
flowchart TD
    IN[Missed call / text / web form] --> API[FastAPI webhooks]
    API -->|save event| E[(events)]
    API -->|queue job| Q[Redis / RQ]
    Q --> W[Worker]
    W -->|read events| E
    W -->|update lead state| P[(lead_projection)]
    W -->|create tasks| T[(tasks)]

    H[Heartbeat, every 15s] --> S1[1. Queue texts that are due]
    S1 --> S2[2. Send queued texts]
    S2 --> S3[3. Process new events]
    S3 --> S4[4. Alert the owner about overdue tasks]
    S1 --> O[(sms_outbox)]
    S4 --> O
    O --> S2
    S2 --> TW[Twilio]
    S2 -->|save sent event| E

    WEB[Next.js dashboard] -->|proxy adds the sign-in token| CRM[FastAPI CRM routes]
    IOS[SwiftUI app] --> CRM
    CRM --> P
```

## Design

**Event sourcing.** Postgres is the source of truth. Changes to a lead are saved as rows in an append-only `events` table, and the lead's current state is worked out from them: NEW, ACKED, FOLLOWUP_PENDING, COMPLETED, DONE. A Postgres advisory lock makes sure only one worker processes a lead at a time.

**Outbox and idempotency keys.** Automated texts are first saved to an `sms_outbox` table in the same transaction as the event that asked for them, then sent by the worker. Every event and every outbound text has a unique key per business, so a webhook that arrives twice or a job that runs again doesn't queue the same text twice.

**Sending.** Each text is locked while it is being sent, so two workers don't send the same one. A failed text is retried after 1, 4, 16 and 64 minutes, then left as failed. Delivery is at least once, not exactly once: if the worker crashes after Twilio accepts a text but before that is saved, the text can go out again.

**Heartbeat.** One job runs every 15 seconds and schedules its next run before doing any work, so an error in one run doesn't stop the clock.

**STOP.** A text that says exactly `stop`, `unsubscribe`, `cancel`, `end` or `quit`, in any case, opts that person out of every text from that business. That covers texts already queued, manual texts from the dashboard, and any other lead with the same phone number. Other wording, such as "please stop", counts as a normal reply. There is no way to opt back in yet.

**Access.** Each business belongs to one signed-in user. The API checks the Kinde token's signature, issuer, expiry and audience, then checks ownership on every route that names a business, lead or task. It won't start with real texting on unless an audience is set.

**Webhooks.** Calls and texts from Twilio are checked against the `X-Twilio-Signature` header. The check is only skipped when `SMS_PROVIDER=stub`. The public web form is limited to 10 requests a minute.

## Owner texts

Overdue alerts end with a short reference, and the owner can reply:

- `DONE a1b2c3d4` closes that task.
- `SNOOZE a1b2c3d4` reopens that task for 24 hours and restarts its alerts.

These act on the one task, not the whole lead. Marking a job complete happens in the dashboard or the iOS app.

## The apps

| Folder | What it is |
|---|---|
| `apps/api` | FastAPI and psycopg 3. Webhooks, CRM routes, business rules and SQL migrations |
| `apps/worker` | RQ worker: lead processing, the heartbeat, sending and overdue alerts |
| `apps/web` | Next.js 14, TypeScript and Tailwind. A board of leads by state with a filter, each lead's texts, notes and activity, manual texting, and a list of overdue tasks |
| `apps/ios` | SwiftUI app for the same API, with OAuth sign-in and tokens kept in the Keychain. Not covered by the tests or CI |

## Run it locally

You need Docker, Python 3.12, Node 20 and a free [Kinde](https://kinde.com) account for sign-in. No Twilio account is needed: with `SMS_PROVIDER=stub`, texts are saved and marked as sent but never leave your machine.

**On Windows**, the worker needs Linux because RQ uses `fork`. Install Docker Desktop and Ubuntu on WSL 2 (`wsl --install`). Run steps 1 and 6 and every `docker` command in PowerShell, and the rest in the Ubuntu terminal, from the same folder. `C:\code\crm` is `/mnt/c/code/crm` in Ubuntu. If `python3 -m venv` fails there, run `sudo apt install python3-venv`.

1. Start Postgres and Redis, and create the two settings files. In PowerShell, `cp` works too.
   ```bash
   docker compose up -d db redis
   cp .env.example .env
   cp apps/web/.env.local.example apps/web/.env.local
   ```

2. In Kinde, add a back-end web application. Set its callback URL to `http://localhost:3000/api/auth/kinde_callback` and its logout redirect URL to `http://localhost:3000`. Put its domain in `KINDE_ISSUER_URL` in both files, and its client ID and secret in `apps/web/.env.local`.

3. Install the Python packages, create the tables and add demo data (one business and ten made-up leads).
   ```bash
   python3 -m venv ~/.venvs/crm
   source ~/.venvs/crm/bin/activate
   pip install -e ".[dev]"
   export PYTHONPATH=.:apps/api
   python scripts/migrate.py
   python scripts/seed.py
   ```

4. Start the API.
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

5. In a second terminal, start the heartbeat and the worker.
   ```bash
   source ~/.venvs/crm/bin/activate
   export PYTHONPATH=.:apps/api
   python scripts/schedule_jobs.py
   python apps/worker/worker.py
   ```

6. In a third terminal, start the dashboard and open http://localhost:3000.
   ```bash
   cd apps/web
   npm ci
   npm run dev
   ```

7. The demo business has no owner yet. After signing in, open http://localhost:3000/api/user, copy your `id`, and run this with it:
   ```bash
   docker compose exec db psql -U postgres -d sms_enforcer -c "UPDATE businesses SET kinde_user_id = 'YOUR_ID'"
   ```

To send in a test lead, use the business ID from the dashboard's address bar. On Windows, run it in the Ubuntu terminal.

```bash
curl -X POST http://localhost:8000/webhooks/webform/BUSINESS_ID \
  -H "Content-Type: application/json" \
  -d '{"phone": "+15551001099", "name": "Test Lead", "submission_id": "test-1"}'
```

[`scripts/RUNBOOK_COMMANDS_DEMO.md`](scripts/RUNBOOK_COMMANDS_DEMO.md) has SQL for looking at overdue tasks, alerts and owner commands.

## Tests

The tests use a real Postgres and Redis. Only the text provider and the sign-in are faked. They empty the database they run on, so they refuse any database whose name doesn't end in `_test`.

```bash
docker compose exec db createdb -U postgres sms_enforcer_test
pytest
ruff check .
```

They cover the full lead flow, STOP, reply pauses, two senders running at once, failed sends, retries, token checks, and one owner trying to open another owner's data on every route. GitHub Actions runs them on each pull request, along with the dashboard's production build.

## How it was built

I built this with Claude Code, using a set of agents with separate jobs (backend, frontend, iOS and others). Their instructions and notes are in `.claude/`. The December 2026 fixes and tests were also written with Claude Code.
