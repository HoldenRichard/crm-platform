# frontend-agent Memory

## Patterns & Conventions

### API calls
- All client-side fetch calls MUST use `/api/proxy/` prefix (not `/api/` or direct backend URL).
- `LeadCard.tsx` had a bug using `/api/crm/...` — correct path is `/api/proxy/crm/...`.
- `api.ts` client already uses `BASE = '/api/proxy'` — always use the `api.*` helpers when possible.

### Component structure
- Glass UI: `glass` class for cards, `glass-hover` for interactive cards.
- State badges: `bg-{color}-500/15 text-{color}-300 border-{color}-500/25` pattern for pills.
- Loading states: `Loader2` from lucide-react with `animate-spin` for in-place loading.
- Disabled states: `disabled:opacity-40 disabled:cursor-not-allowed` on buttons.

### Escalation levels (FailuresList)
- L1: `ACK_DUE` — blue pill
- L2: `FOLLOWUP_1_DUE`, `FOLLOWUP_2_DUE` — amber pill
- L3: `FOLLOWUP_3_DUE`, `REVIEW_DUE`, `ALERT` — red pill

### Error boundaries
- Must add `error.tsx` alongside every `page.tsx` in dynamic routes.
- Pattern: `'use client'` + `useEffect(() => console.error(error), [error])` + glass card with retry button.

### Loading skeletons
- Use `Skeleton` component from `@/components/ui/Skeleton`.
- Match the layout of the real page for visual stability.

## Project-Specific Notes — sms-enforcer

### Stack
- Next.js 14 App Router, React 18, TypeScript strict
- Tailwind CSS dark mode only, glassmorphism (globals.css defines `.glass`, `.glass-hover`)
- Kinde Auth — all API calls go through `/api/proxy/[...path]/route.ts` which injects the token
- Fira Sans / Fira Code fonts (NOT Space Grotesk — project uses Fira family)

### Key files
- `apps/web/src/lib/api.ts` — client API helper (always use this, not raw fetch)
- `apps/web/src/lib/types.ts` — Task, Lead, Business, Metrics, SMSThread, LeadTimeline
- `apps/web/src/lib/utils.ts` — `cn`, `timeAgo`, `formatPhone`

### Lead state machine
- States: NEW → ACKED → FOLLOWUP_PENDING → COMPLETED → DONE
- `api.leads.complete(id)` hits `POST /admin/leads/{id}/complete` (not the state machine path)
- `api.leads.setState(id, state)` hits `POST /crm/leads/{id}/state`
- Lead has `paused_until` (from timeline) and `unsubscribed` flags

### Task type to escalation level mapping
- L1: ACK_DUE
- L2: FOLLOWUP_1_DUE, FOLLOWUP_2_DUE
- L3: FOLLOWUP_3_DUE, REVIEW_DUE, ALERT

### failures_ui.py
- The HTML page at /admin/ui/failures/{business_id} is READ ONLY.
- It is a legacy dev convenience — it calls the backend directly without auth headers.
- The production path is the Next.js page at /failures/[businessId] which uses the proxy.

## What Worked
- Optimistic state updates in LeadCard (setOptimisticState before await)
- Collapsible timeline in LeadDetail
- Auto-refresh interval in FailuresPage (30s)

## What Failed
- Nothing documented yet

## Unused Sessions
- 2026-04-02: Initial session — built out all components from scratch before this agent was spun up.
