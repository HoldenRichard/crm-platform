# Orchestrator Memory

## Active Projects

### sms-enforcer (repo root)
**Status:** Frontend fixes completed 2026-04-02

**What was completed by the frontend agent (2026-04-02):**
- Fixed LeadCard.tsx: wrong API path `/api/crm/...` changed to `/api/proxy/crm/...` (was silently failing state updates)
- Added escalation level (L1/L2/L3) column to FailuresList.tsx with color-coded pills
- Added "Mark Job Complete" button to LeadDetail.tsx calling `POST /admin/leads/{id}/complete`
- Added error.tsx to /failures/[businessId]/ and /leads/[leadId]/ (both were missing error boundaries)
- Task 1 (HTML page auth): Chose Option B — Next.js failures page is already fully production-ready with auth via proxy. The HTML page in failures_ui.py is dev-only (READ ONLY, not modified).

**Skipped / already working:**
- Manual SMS: already implemented in LeadDetail
- Notes/memo field: already implemented in LeadDetail (saveNote)
- Pause/Unsubscribe: Pause shown as informational banner; no pause/unsubscribe action endpoint exists in api.ts or visible backend routes
- KanbanBoard click navigation: already implemented (LeadCard wrapped in Link)
- MetricsBar: already shows total leads, overdue count, SMS today, active count
- Loading skeletons: already exist for dashboard, failures, leads

## Established Patterns

### Proxy pattern
All browser-side API calls go to `/api/proxy/[...path]` — the route.ts injects Kinde auth tokens.
Never call the backend directly from the browser.

### Glass UI
`.glass` + `.glass-hover` from globals.css. State pill pattern: `bg-{color}-500/15 text-{color}-300 border-{color}-500/25`.

### Font
Project uses Fira Sans + Fira Code (NOT Space Grotesk despite the vibe kit default).

## Agent Usage Log
- 2026-04-02: Frontend agent ran as standalone (this session). Backend agent not used. MCP agents not needed.

## Key Decisions

- Kinde auth is handled server-side by the Next.js proxy route — no client-side token management needed.
- failures_ui.py HTML page left as-is (dev convenience, backend team owns it). Next.js page is the authoritative production UI.
- Escalation levels are derived from task_type (not a separate field from the backend).

## What's Working
- All API calls through /api/proxy are authenticated automatically
- FailuresList: resolve + snooze buttons work, now has escalation level
- LeadDetail: full SMS thread, notes, state machine, mark complete button
- KanbanBoard: search filter, click-through to lead detail, optimistic state updates

## Session 2026-04-02 (orchestrator direct)
**Fixed:**
- `types.ts` FailuresResponse was stale shape `{ count, failures }` — updated to `{ total, limit, offset, items }` to match backend's paginated response
- `failures/page.tsx` used `data.failures` (undefined) — fixed to `data.items`
- `failures_ui.py` HTML JS fetch calls now route through `/api/proxy/` instead of hitting FastAPI directly, so auth header is injected. `data.failures` → `data.items` also fixed in the HTML page.

**Backend was already fully fixed (connection pool, rate limiting, timezone validation, pagination, outbox mapping, ManualSMS send_one, BusinessCreate UUID).**

## What's Remaining (needs admin/user input)
- Kinde credentials: `KINDE_ISSUER_URL`, `KINDE_CLIENT_ID`, `KINDE_CLIENT_SECRET`, `KINDE_REDIRECT_URI`, optional `KINDE_AUDIENCE`
- Twilio credentials: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`
- Production URL config: `APP_BASE_URL`, `ALLOWED_ORIGINS`
- No pause/unsubscribe action endpoint in api.ts — backend needs to add if desired
