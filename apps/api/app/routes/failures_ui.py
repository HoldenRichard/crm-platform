from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.auth import get_current_user
from app.db.session import get_conn
from app.services.event_store import EventStore
from app.services.task_enforcer import TaskEnforcer

router = APIRouter(prefix="/admin", tags=["admin-failures"])


class FailuresResponse(BaseModel):
    business_id: str
    total: int
    limit: int
    offset: int
    items: list[dict[str, Any]]


def _assert_biz_owner(conn, business_id: UUID, kinde_sub: str) -> None:
    """Raises 403 if the business doesn't belong to this Kinde user."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM businesses WHERE id=%s AND kinde_user_id=%s",
            (business_id, kinde_sub),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=403, detail="Access denied")


def _assert_task_owner(conn, task_id: UUID, kinde_sub: str) -> dict:
    """Returns task info if the task belongs to a business owned by this user. Raises 403 otherwise."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT t.id, t.business_id, t.lead_id, t.task_type
            FROM tasks t
            JOIN businesses b ON b.id = t.business_id
            WHERE t.id = %s AND b.kinde_user_id = %s
            """,
            (task_id, kinde_sub),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=403, detail="Access denied")
    return {
        "task_id": str(row[0]),
        "business_id": str(row[1]),
        "lead_id": str(row[2]),
        "task_type": row[3],
    }


def _assert_lead_owner(conn, lead_id: UUID, kinde_sub: str) -> None:
    """Raises 403 if the lead's business doesn't belong to this Kinde user."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM leads l
            JOIN businesses b ON b.id = l.business_id
            WHERE l.id = %s AND b.kinde_user_id = %s
            """,
            (lead_id, kinde_sub),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=403, detail="Access denied")


@router.get("/failures/{business_id}", response_model=FailuresResponse)
def get_failures(
    business_id: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: dict = Depends(get_current_user),
) -> dict:
    """
    Failure-first API: only shows broken things.
    Returns overdue obligations (tasks.status='OVERDUE') with minimal context.

    Supports pagination via `limit` (default 50, max 200) and `offset` query params.
    Response includes `total` (full count) so callers can render page controls.
    """
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            # Total count (unpaginated) for pagination metadata.
            cur.execute(
                """
                SELECT COUNT(*)
                FROM tasks t
                WHERE t.business_id = %s
                  AND t.status = 'OVERDUE'
                """,
                (biz_id,),
            )
            total: int = int(cur.fetchone()[0])

            cur.execute(
                """
                SELECT
                  t.id as task_id,
                  t.lead_id,
                  l.primary_phone AS lead_phone,
                  t.task_type,
                  t.status,
                  t.due_at,
                  COALESCE(lp.state, '') AS state,
                  COALESCE(lp.unsubscribed, false) AS unsubscribed,
                  lp.last_touch_at
                FROM tasks t
                JOIN leads l ON l.id = t.lead_id
                LEFT JOIN lead_projection lp ON lp.lead_id = t.lead_id
                WHERE t.business_id = %s
                  AND t.status = 'OVERDUE'
                ORDER BY t.due_at ASC
                LIMIT %s OFFSET %s
                """,
                (biz_id, limit, offset),
            )
            rows = cur.fetchall()

    now = datetime.now(timezone.utc)

    items = []
    for (task_id, lead_id, lead_phone, task_type, status, due_at, state, unsubscribed, last_touch_at) in rows:
        overdue_minutes = None
        if due_at is not None:
            overdue_minutes = int((now - due_at).total_seconds() // 60)

        items.append(
            {
                "task_id": str(task_id),
                "lead_id": str(lead_id),
                "lead_phone": lead_phone,
                "task_type": task_type,
                "status": status,
                "due_at": due_at.isoformat() if due_at else None,
                "overdue_minutes": overdue_minutes,
                "state": state,
                "unsubscribed": bool(unsubscribed),
                "last_touch_at": last_touch_at.isoformat() if last_touch_at else None,
            }
        )

    return {
        "business_id": business_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.post("/tasks/{task_id}/resolve")
def resolve_task(task_id: str, user: dict = Depends(get_current_user)) -> dict:
    """
    Manual operator action:
    - remove an overdue task from failures by marking it RESOLVED
    - emits an event for auditability
    """
    try:
        tid = UUID(task_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid task_id")

    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        # Ownership check before mutation
        _assert_task_owner(conn, tid, user["sub"])

        enforcer = TaskEnforcer(conn)

        result = enforcer.resolve_task(tid, now, reason="MANUAL")
        if not result:
            raise HTTPException(status_code=404, detail="task not found")

        store = EventStore(conn)
        store.append_event(
            business_id=UUID(result["business_id"]),
            lead_id=UUID(result["lead_id"]),
            event_type="TASK_RESOLVED_MANUAL",
            idempotency_key=f"task:{result['task_id']}:resolved",
            payload={"task_type": result["task_type"]},
        )

        conn.commit()

    return {"ok": True, "task_id": task_id}


@router.post("/tasks/{task_id}/snooze")
def snooze_task(task_id: str, user: dict = Depends(get_current_user)) -> dict:
    """
    Manual operator action:
    - push the obligation forward by 24 hours
    - clears OVERDUE by setting status back to OPEN and moving due_at
    - emits an event for auditability
    """
    try:
        tid = UUID(task_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid task_id")

    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        # Ownership check before mutation
        _assert_task_owner(conn, tid, user["sub"])

        enforcer = TaskEnforcer(conn)

        result = enforcer.snooze_task_24h(tid, now)
        if not result:
            raise HTTPException(status_code=404, detail="task not found")

        store = EventStore(conn)
        store.append_event(
            business_id=UUID(result["business_id"]),
            lead_id=UUID(result["lead_id"]),
            event_type="TASK_SNOOZED_24H",
            idempotency_key=f"task:{result['task_id']}:snooze:{result['snoozed_until']}",
            payload={"task_type": result["task_type"], "snoozed_until": result["snoozed_until"]},
        )

        conn.commit()

    return {"ok": True, "task_id": task_id, "snoozed_until": result["snoozed_until"]}


@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(lead_id: str, user: dict = Depends(get_current_user)) -> dict:
    """
    Minimal lead timeline for debugging/ops:
    - append-only events for this lead
    - current tasks for this lead
    - projection snapshot (derived state)
    """
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    with get_conn() as conn:
        _assert_lead_owner(conn, lid, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, business_id, primary_phone AS lead_phone, name, source, created_at
                FROM leads
                WHERE id = %s
                """,
                (lid,),
            )
            lead_row = cur.fetchone()
            if not lead_row:
                raise HTTPException(status_code=404, detail="lead not found")

            (lead_id_db, business_id, lead_phone, name, source, created_at) = lead_row

            cur.execute(
                """
                SELECT id, event_type, created_at, payload
                FROM events
                WHERE lead_id = %s
                ORDER BY id ASC
                """,
                (lid,),
            )
            events = [
                {
                    "id": int(r[0]),
                    "event_type": r[1],
                    "created_at": r[2].isoformat() if r[2] else None,
                    "payload": r[3],
                }
                for r in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT id, task_type, status, due_at, snoozed_until, resolved_at, resolved_reason, created_at
                FROM tasks
                WHERE lead_id = %s
                ORDER BY created_at ASC
                """,
                (lid,),
            )
            tasks = [
                {
                    "id": str(r[0]),
                    "task_type": r[1],
                    "status": r[2],
                    "due_at": r[3].isoformat() if r[3] else None,
                    "snoozed_until": r[4].isoformat() if r[4] else None,
                    "resolved_at": r[5].isoformat() if r[5] else None,
                    "resolved_reason": r[6],
                    "created_at": r[7].isoformat() if r[7] else None,
                }
                for r in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT state, last_event_id, acknowledged_at, completed_at, review_sent_at,
                       last_touch_at, paused_until, unsubscribed, updated_at
                FROM lead_projection
                WHERE lead_id = %s
                """,
                (lid,),
            )
            pr = cur.fetchone()
            projection = None
            if pr:
                (
                    state,
                    last_event_id,
                    acknowledged_at,
                    completed_at,
                    review_sent_at,
                    last_touch_at,
                    paused_until,
                    unsubscribed,
                    updated_at,
                ) = pr
                projection = {
                    "state": state,
                    "last_event_id": int(last_event_id) if last_event_id is not None else None,
                    "acknowledged_at": acknowledged_at.isoformat() if acknowledged_at else None,
                    "completed_at": completed_at.isoformat() if completed_at else None,
                    "review_sent_at": review_sent_at.isoformat() if review_sent_at else None,
                    "last_touch_at": last_touch_at.isoformat() if last_touch_at else None,
                    "paused_until": paused_until.isoformat() if paused_until else None,
                    "unsubscribed": bool(unsubscribed) if unsubscribed is not None else False,
                    "updated_at": updated_at.isoformat() if updated_at else None,
                }

    return {
        "lead": {
            "id": str(lead_id_db),
            "business_id": str(business_id),
            "lead_phone": lead_phone,
            "name": name,
            "source": source,
            "created_at": created_at.isoformat() if created_at else None,
        },
        "projection": projection,
        "tasks": tasks,
        "events": events,
    }


@router.get("/ui/failures/{business_id}", response_class=HTMLResponse)
def failures_ui(business_id: str, user: dict = Depends(get_current_user)) -> str:
    """
    Failure-first UI (no dashboard):
    - shows overdue tasks only
    - links to lead timeline
    - action buttons: resolve / snooze 24h

    Auth is handled server-side — the page fetches via /api/proxy so the
    Next.js layer injects the Kinde token automatically.

    IMPORTANT: this is intentionally NOT an f-string. We replace a placeholder
    to avoid brace-escaping bugs in HTML/CSS/JS templates.
    """
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")
    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])

    html = r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>CRM Platform &middot; Failures</title>
  <style>
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, Arial; margin: 24px; }
    .wrap { max-width: 1100px; margin: 0 auto; }
    h1 { margin: 0 0 8px; font-size: 20px; }
    .sub { color: #666; margin: 0 0 18px; }
    .card { border: 1px solid #ddd; border-radius: 10px; padding: 14px 14px; margin: 14px 0; }
    .ok { padding: 18px; border: 1px solid #d7f0d7; background: #f2fff2; border-radius: 10px; }
    table { width: 100%; border-collapse: collapse; }
    th, td { padding: 10px 8px; border-bottom: 1px solid #eee; text-align: left; font-size: 14px; vertical-align: middle; }
    th { font-size: 12px; color: #555; text-transform: uppercase; letter-spacing: .04em; }
    a { color: #0b57d0; text-decoration: none; }
    a:hover { text-decoration: underline; }
    .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; background: #f3f3f3; font-size: 12px; }
    .danger { background: #fff1f0; border: 1px solid #ffd6d3; }
    .btn { border: 1px solid #ddd; background: #fff; border-radius: 8px; padding: 6px 10px; cursor: pointer; font-size: 12px; }
    .btn:hover { background: #fafafa; }
    .btn:disabled { opacity: .45; cursor: not-allowed; }
    .btn-primary { border-color: #c9dcff; }
    .btn-warn { border-color: #ffd6d3; }
    .actions { display:flex; gap:8px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Failures</h1>
    <p class="sub">Business: <span class="pill" id="biz-label"></span> &middot; Only overdue obligations are shown.</p>

    <div id="content" class="card">Loading&hellip;</div>
  </div>

<script>
// XSS-safe text helper
function esc(str) {
  const d = document.createElement('div');
  d.appendChild(document.createTextNode(String(str ?? '')));
  return d.innerHTML;
}

const BIZ_ID = __BUSINESS_ID_JSON__;
document.getElementById('biz-label').textContent = BIZ_ID;

// All API calls go through the Next.js proxy (/api/proxy/...) so the Kinde
// auth token is automatically injected server-side.  Direct calls to /admin/*
// will 401 in production without a Bearer token.
const PROXY = '/api/proxy';

async function post(url) {
  const res = await fetch(url, { method: 'POST' });
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(res.status + ' ' + txt);
  }
  return await res.json().catch(() => ({ ok: true }));
}

async function reload() {
  const el = document.getElementById('content');
  const res = await fetch(PROXY + '/admin/failures/' + BIZ_ID);
  if (!res.ok) {
    el.className = 'card danger';
    el.textContent = 'Failed to load: ' + res.status;
    return;
  }
  const data = await res.json();
  const items = data.items || [];

  if (items.length === 0) {
    el.className = 'ok';
    el.innerHTML = '<strong>All clear.</strong><div style="margin-top:6px;color:#356;">No overdue obligations.</div>';
    return;
  }

  const tbody = document.createElement('tbody');
  items.forEach(it => {
    const mins = (it.overdue_minutes == null) ? '' : (it.overdue_minutes + 'm');
    const due = it.due_at ? new Date(it.due_at).toISOString() : '';
    const unsub = it.unsubscribed ? 'YES' : 'NO';
    const timelineUrl = '/admin/leads/' + esc(it.lead_id) + '/timeline';

    const tr = document.createElement('tr');

    const tdLead = document.createElement('td');
    const a = document.createElement('a');
    a.href = timelineUrl;
    a.target = '_blank';
    a.textContent = it.lead_phone || it.lead_id;
    tdLead.appendChild(a);

    const tdType = document.createElement('td');
    tdType.textContent = it.task_type;

    const tdMins = document.createElement('td');
    tdMins.textContent = mins;

    const tdDue = document.createElement('td');
    tdDue.textContent = due;

    const tdState = document.createElement('td');
    tdState.textContent = it.state || '';

    const tdUnsub = document.createElement('td');
    tdUnsub.textContent = unsub;

    const tdActions = document.createElement('td');
    const actDiv = document.createElement('div');
    actDiv.className = 'actions';

    const btnResolve = document.createElement('button');
    btnResolve.className = 'btn btn-warn';
    btnResolve.textContent = 'Resolve';
    btnResolve.disabled = it.unsubscribed;
    btnResolve.onclick = () => handleResolve(it.task_id);

    const btnSnooze = document.createElement('button');
    btnSnooze.className = 'btn btn-primary';
    btnSnooze.textContent = 'Snooze 24h';
    btnSnooze.disabled = it.unsubscribed;
    btnSnooze.onclick = () => handleSnooze(it.task_id);


    actDiv.append(btnResolve, btnSnooze);
    tdActions.appendChild(actDiv);

    tr.append(tdLead, tdType, tdMins, tdDue, tdState, tdUnsub, tdActions);
    tbody.appendChild(tr);
  });

  el.className = 'card';
  el.innerHTML = '<div style="margin-bottom:10px;"><strong>' + esc(items.length) + ' overdue obligation(s)</strong></div>';
  const table = document.createElement('table');
  table.innerHTML = '<thead><tr><th>Lead</th><th>Task</th><th>Overdue</th><th>Due At</th><th>State</th><th>Unsub</th><th>Actions</th></tr></thead>';
  table.appendChild(tbody);
  el.appendChild(table);
  const note = document.createElement('div');
  note.style = 'margin-top:10px;color:#666;font-size:12px;';
  note.textContent = 'Click a lead to open its timeline. Actions are disabled if unsubscribed.';
  el.appendChild(note);
}

async function handleResolve(taskId) {
  try {
    await post(PROXY + '/admin/tasks/' + taskId + '/resolve');
    await reload();
  } catch (e) {
    alert('Resolve failed: ' + e.message);
  }
}

async function handleSnooze(taskId) {
  try {
    await post(PROXY + '/admin/tasks/' + taskId + '/snooze');
    await reload();
  } catch (e) {
    alert('Snooze failed: ' + e.message);
  }
}

reload();
</script>
</body>
</html>
"""
    import json
    safe_biz_id = json.dumps(str(UUID(business_id)))
    return html.replace("__BUSINESS_ID_JSON__", safe_biz_id)
