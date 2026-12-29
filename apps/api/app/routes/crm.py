from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.auth import get_current_user
from app.db.session import get_conn
from app.domain.lead_states import STATE_SET_PREFIX
from app.services.event_store import EventStore

router = APIRouter(prefix="/crm", tags=["crm"])


def _assert_biz_owner(conn, business_id: UUID, kinde_sub: str) -> None:
    """Raises 403 if the business doesn't belong to this Kinde user."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM businesses WHERE id=%s AND kinde_user_id=%s",
            (business_id, kinde_sub),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=403, detail="Access denied")


def _get_lead_business(conn, lead_id: UUID) -> UUID:
    with conn.cursor() as cur:
        cur.execute("SELECT business_id FROM leads WHERE id=%s", (lead_id,))
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="lead not found")
    return row[0]


# ── Models ────────────────────────────────────────────────────────────────────

class BusinessCreate(BaseModel):
    # NOTE: `id` field intentionally removed — the server always generates
    # the UUID via uuid4() in the route handler.  Clients must not control
    # their own business UUID; it prevents ID-squatting attacks.
    name: str = Field(..., min_length=1, max_length=200)
    owner_phone: str = Field(..., min_length=7, max_length=20)
    timezone: str = Field("America/New_York", max_length=64)
    sms_number: str = Field(..., min_length=7, max_length=20)

    @field_validator("timezone")
    @classmethod
    def timezone_must_be_valid(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, KeyError):
            raise ValueError(
                f"'{v}' is not a recognised IANA timezone. "
                "Use a name like 'America/New_York' or 'Europe/London'."
            )
        return v


class BusinessUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    owner_phone: Optional[str] = Field(None, min_length=7, max_length=20)
    timezone: Optional[str] = Field(None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def timezone_must_be_valid(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, KeyError):
            raise ValueError(
                f"'{v}' is not a recognised IANA timezone. "
                "Use a name like 'America/New_York' or 'Europe/London'."
            )
        return v


VALID_TRANSITIONS: dict[str, list[str]] = {
    "NEW": ["ACKED"],
    "ACKED": ["FOLLOWUP_PENDING", "COMPLETED"],
    "FOLLOWUP_PENDING": ["COMPLETED"],
    "COMPLETED": ["DONE"],
    "DONE": [],
}


VALID_STATES = {"NEW", "ACKED", "FOLLOWUP_PENDING", "COMPLETED", "DONE"}


class StateChange(BaseModel):
    state: str

    @field_validator("state")
    @classmethod
    def state_must_be_valid(cls, v: str) -> str:
        upper = v.upper()
        if upper not in VALID_STATES:
            raise ValueError(f"state must be one of {sorted(VALID_STATES)}")
        return upper


# ── Businesses ────────────────────────────────────────────────────────────────

@router.get("/businesses")
def list_businesses(user: dict = Depends(get_current_user)):
    kinde_sub = user["sub"]
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, owner_phone, timezone, sms_number, created_at
                FROM businesses
                WHERE kinde_user_id = %s
                ORDER BY created_at DESC
                """,
                (kinde_sub,),
            )
            rows = cur.fetchall()
    return [
        {
            "id": str(r[0]),
            "name": r[1],
            "owner_phone": r[2],
            "timezone": r[3],
            "sms_number": r[4],
            "created_at": r[5].isoformat() if r[5] else None,
        }
        for r in rows
    ]


@router.post("/businesses", status_code=201)
def create_business(body: BusinessCreate, user: dict = Depends(get_current_user)):
    kinde_sub = user["sub"]
    biz_id = uuid4()  # Always server-generated; clients never supply the ID.
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO businesses (id, name, owner_phone, timezone, sms_number, kinde_user_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                RETURNING id
                """,
                (biz_id, body.name, body.owner_phone, body.timezone, body.sms_number, kinde_sub),
            )
            row = cur.fetchone()
        conn.commit()

    if not row:
        raise HTTPException(status_code=409, detail="business id already exists")
    return {"id": str(biz_id), "name": body.name}


@router.patch("/businesses/{business_id}")
def update_business(business_id: str, body: BusinessUpdate, user: dict = Depends(get_current_user)):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    # Only include fields that were explicitly provided (not None)
    _allowed_columns = {"name", "owner_phone", "timezone"}
    updates = {k: v for k, v in body.model_dump().items() if k in _allowed_columns and v is not None}
    if not updates:
        raise HTTPException(status_code=422, detail="no valid fields to update")

    # Column names are from the hardcoded _allowed_columns whitelist — safe to interpolate
    set_clause = ", ".join(f"{k} = %s" for k in updates)
    values = list(updates.values()) + [biz_id]

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE businesses SET {set_clause} WHERE id=%s RETURNING id",  # noqa: S608
                values,
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="business not found")
        conn.commit()

    return {"id": business_id, **updates}


@router.get("/businesses/{business_id}")
def get_business(business_id: str, user: dict = Depends(get_current_user)):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, owner_phone, timezone, sms_number, created_at
                FROM businesses WHERE id=%s
                """,
                (biz_id,),
            )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="business not found")
    return {
        "id": str(row[0]),
        "name": row[1],
        "owner_phone": row[2],
        "timezone": row[3],
        "sms_number": row[4],
        "created_at": row[5].isoformat() if row[5] else None,
    }


# ── Leads ─────────────────────────────────────────────────────────────────────

@router.get("/businesses/{business_id}/leads")
def list_leads(
    business_id: str,
    state: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    user: dict = Depends(get_current_user),
):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    offset = (page - 1) * per_page

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            if state:
                cur.execute(
                    """
                    SELECT l.id, l.primary_phone, l.name, l.source, l.created_at,
                           COALESCE(p.state, 'NEW') AS state,
                           p.last_touch_at, COALESCE(p.unsubscribed, false),
                           p.acknowledged_at, p.completed_at, p.paused_until
                    FROM leads l
                    LEFT JOIN lead_projection p ON p.lead_id = l.id
                    WHERE l.business_id = %s AND COALESCE(p.state, 'NEW') = %s
                    ORDER BY l.created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (biz_id, state, per_page, offset),
                )
            else:
                cur.execute(
                    """
                    SELECT l.id, l.primary_phone, l.name, l.source, l.created_at,
                           COALESCE(p.state, 'NEW') AS state,
                           p.last_touch_at, COALESCE(p.unsubscribed, false),
                           p.acknowledged_at, p.completed_at, p.paused_until
                    FROM leads l
                    LEFT JOIN lead_projection p ON p.lead_id = l.id
                    WHERE l.business_id = %s
                    ORDER BY l.created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (biz_id, per_page, offset),
                )
            rows = cur.fetchall()

    return [
        {
            "id": str(r[0]),
            "phone": r[1],
            "name": r[2],
            "source": r[3],
            "created_at": r[4].isoformat() if r[4] else None,
            "state": r[5],
            "last_touch_at": r[6].isoformat() if r[6] else None,
            "unsubscribed": bool(r[7]),
            "acknowledged_at": r[8].isoformat() if r[8] else None,
            "completed_at": r[9].isoformat() if r[9] else None,
            "paused_until": r[10].isoformat() if r[10] else None,
        }
        for r in rows
    ]


# ── Metrics ───────────────────────────────────────────────────────────────────

@router.get("/businesses/{business_id}/metrics")
def get_metrics(business_id: str, user: dict = Depends(get_current_user)):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT COALESCE(p.state, 'NEW') AS state, COUNT(*) AS cnt
                FROM leads l
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.business_id = %s
                GROUP BY 1
                """,
                (biz_id,),
            )
            state_rows = cur.fetchall()

            cur.execute(
                "SELECT COUNT(*) FROM tasks WHERE business_id=%s AND status='OVERDUE'",
                (biz_id,),
            )
            overdue_count = int(cur.fetchone()[0])

            cur.execute(
                """
                SELECT COUNT(*) FROM sms_outbox
                WHERE business_id=%s AND status='SENT'
                  AND sent_at >= date_trunc('day', now() AT TIME ZONE 'UTC')
                """,
                (biz_id,),
            )
            sms_today = int(cur.fetchone()[0])

            cur.execute(
                "SELECT COUNT(*) FROM leads WHERE business_id=%s",
                (biz_id,),
            )
            total_leads = int(cur.fetchone()[0])

    by_state = {r[0]: int(r[1]) for r in state_rows}
    return {
        "total_leads": total_leads,
        "overdue_tasks": overdue_count,
        "sms_sent_today": sms_today,
        "by_state": {
            "NEW": by_state.get("NEW", 0),
            "ACKED": by_state.get("ACKED", 0),
            "FOLLOWUP_PENDING": by_state.get("FOLLOWUP_PENDING", 0),
            "COMPLETED": by_state.get("COMPLETED", 0),
            "DONE": by_state.get("DONE", 0),
        },
    }


# ── SMS Thread ────────────────────────────────────────────────────────────────

@router.get("/leads/{lead_id}/sms-thread")
def get_sms_thread(lead_id: str, user: dict = Depends(get_current_user)):
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    with get_conn() as conn:
        biz_id = _get_lead_business(conn, lid)
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.id, l.business_id, l.primary_phone, l.name, l.source, l.created_at,
                       COALESCE(p.state, 'NEW') AS state,
                       COALESCE(p.unsubscribed, false) AS unsubscribed
                FROM leads l
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.id=%s
                """,
                (lid,),
            )
            lead_row = cur.fetchone()
            if not lead_row:
                raise HTTPException(status_code=404, detail="lead not found")
            (lead_id_db, business_id, phone, name, source, lead_created_at, lead_state, unsubscribed) = lead_row

            cur.execute(
                """
                SELECT id, body, purpose, status, created_at, sent_at
                FROM sms_outbox
                WHERE lead_id=%s
                ORDER BY created_at ASC
                """,
                (lid,),
            )
            outbound = cur.fetchall()

            cur.execute(
                """
                SELECT id, created_at, payload
                FROM events
                WHERE lead_id=%s
                  AND event_type = 'INBOUND_SMS_RECEIVED'
                ORDER BY id ASC
                """,
                (lid,),
            )
            inbound_events = cur.fetchall()

    messages = []
    for row in outbound:
        (msg_id, body, purpose, status, created_at_o, sent_at) = row
        messages.append({
            "id": str(msg_id),
            "direction": "outbound",
            "body": body,
            "purpose": purpose,
            "status": status,
            "timestamp": (sent_at or created_at_o).isoformat(),
        })
    for row in inbound_events:
        (event_id, created_at_e, payload) = row
        body = (payload or {}).get("body", "")
        messages.append({
            "id": f"evt:{event_id}",
            "direction": "inbound",
            "body": body,
            "purpose": "REPLY",
            "status": "RECEIVED",
            "timestamp": created_at_e.isoformat() if created_at_e else "",
        })

    messages.sort(key=lambda m: m["timestamp"])

    return {
        "lead": {
            "id": str(lead_id_db),
            "phone": phone,
            "name": name,
            "source": source,
            "created_at": lead_created_at.isoformat() if lead_created_at else None,
            "state": lead_state,
            "unsubscribed": unsubscribed,
        },
        "messages": messages,
    }


# ── Manual SMS Send ──────────────────────────────────────────────────────────

class ManualSMS(BaseModel):
    body: str = Field(..., min_length=1, max_length=1600)
    # idempotency_key is optional — client can supply one for safe retries.
    # If absent, a server-side UUID is used (each call is treated as a new message).
    idempotency_key: Optional[str] = Field(None, max_length=200)


@router.post("/leads/{lead_id}/sms", status_code=201)
def send_manual_sms(lead_id: str, body: ManualSMS, user: dict = Depends(get_current_user)):
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    if not body.body.strip():
        raise HTTPException(status_code=422, detail="body cannot be empty")

    from app.services.messaging import MessagingService, has_opted_out
    from app.services.outbox_sender import OutboxSender

    with get_conn() as conn:
        biz_id = _get_lead_business(conn, lid)
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                "SELECT business_id, primary_phone FROM leads WHERE id=%s",
                (lid,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="lead not found")
            business_id, to_phone = row[0], row[1]

        if has_opted_out(conn, business_id, to_phone):
            raise HTTPException(status_code=409, detail="This person replied STOP, so they can't be texted")

        # Use client-supplied key for idempotent retries, otherwise generate a
        # fresh UUID so each deliberate send is treated as a distinct message.
        idempotency_key = f"manual:{lid}:{body.idempotency_key or uuid4()}"
        svc = MessagingService(conn)
        outbox_id = svc.queue_sms(
            business_id=business_id,
            lead_id=lid,
            to_phone=to_phone,
            body=body.body.strip(),
            purpose="MANUAL",
            idempotency_key=idempotency_key,
        )

        now = datetime.now(timezone.utc)
        conn.commit()

    # Send the specific outbox row just inserted (avoids send_batch() picking
    # up a different pending message when there are multiple in the queue).
    with get_conn() as send_conn:
        OutboxSender(send_conn).send_one(outbox_id)

    # Re-read final status from DB
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, body FROM sms_outbox WHERE id=%s", (outbox_id,))
            status, sent_body = cur.fetchone()

    return {
        "id": str(outbox_id),
        "direction": "outbound",
        "body": sent_body,
        "purpose": "MANUAL",
        "status": status,
        "timestamp": now.isoformat(),
    }


# ── Lead State Change ─────────────────────────────────────────────────────────

@router.post("/leads/{lead_id}/state")
def advance_lead_state(lead_id: str, body: StateChange, user: dict = Depends(get_current_user)):
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    new_state = body.state.upper()

    with get_conn() as conn:
        biz_id = _get_lead_business(conn, lid)
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.business_id, COALESCE(p.state, 'NEW')
                FROM leads l
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.id=%s
                """,
                (lid,),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="lead not found")
            business_id, current_state = row[0], row[1]

            allowed = VALID_TRANSITIONS.get(current_state, [])
            if new_state not in allowed:
                raise HTTPException(
                    status_code=422,
                    detail=f"Cannot transition {current_state} → {new_state}. Allowed: {allowed}",
                )

            now = datetime.now(timezone.utc)
            cur.execute(
                """
                INSERT INTO lead_projection (lead_id, business_id, state, last_touch_at, acknowledged_at, completed_at)
                VALUES (%s, %s, %s, %s,
                    CASE WHEN %s = 'ACKED' THEN %s ELSE NULL END,
                    CASE WHEN %s IN ('COMPLETED','DONE') THEN %s ELSE NULL END
                )
                ON CONFLICT (lead_id) DO UPDATE SET
                    state = EXCLUDED.state,
                    last_touch_at = EXCLUDED.last_touch_at,
                    acknowledged_at = COALESCE(lead_projection.acknowledged_at, EXCLUDED.acknowledged_at),
                    completed_at = COALESCE(lead_projection.completed_at, EXCLUDED.completed_at)
                """,
                (lid, business_id, new_state, now, new_state, now, new_state, now),
            )
        # Lead state is rebuilt from events, so a change with no event would be undone.
        EventStore(conn).append_event(
            business_id=business_id,
            lead_id=lid,
            event_type=f"{STATE_SET_PREFIX}{new_state}",
            idempotency_key=f"state_set:{lid}:{uuid4()}",
            payload={},
        )
        conn.commit()

    return {"lead_id": str(lid), "state": new_state}


# ── SMS Templates ─────────────────────────────────────────────────────────────

VALID_TEMPLATE_PURPOSES = {"ACK", "FOLLOWUP", "REVIEW"}


class TemplateUpsert(BaseModel):
    body: str = Field(..., min_length=1, max_length=1600)


@router.get("/businesses/{business_id}/templates")
def list_templates(business_id: str, user: dict = Depends(get_current_user)):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                "SELECT purpose, body, updated_at FROM sms_templates WHERE business_id=%s ORDER BY purpose",
                (biz_id,),
            )
            rows = cur.fetchall()

    return [
        {"purpose": r[0], "body": r[1], "updated_at": r[2].isoformat() if r[2] else None}
        for r in rows
    ]


@router.put("/businesses/{business_id}/templates/{purpose}")
def upsert_template(
    business_id: str,
    purpose: str,
    body: TemplateUpsert,
    user: dict = Depends(get_current_user),
):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    purpose_upper = purpose.upper()
    if purpose_upper not in VALID_TEMPLATE_PURPOSES:
        raise HTTPException(
            status_code=422,
            detail=f"purpose must be one of {sorted(VALID_TEMPLATE_PURPOSES)}",
        )

    with get_conn() as conn:
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO sms_templates (business_id, purpose, body)
                VALUES (%s, %s, %s)
                ON CONFLICT (business_id, purpose) DO UPDATE
                  SET body=EXCLUDED.body, updated_at=now()
                RETURNING purpose, body, updated_at
                """,
                (biz_id, purpose_upper, body.body),
            )
            row = cur.fetchone()
        conn.commit()

    return {"purpose": row[0], "body": row[1], "updated_at": row[2].isoformat() if row[2] else None}


# ── Lead Notes ────────────────────────────────────────────────────────────────

class NoteUpdate(BaseModel):
    note: str


@router.patch("/leads/{lead_id}/note")
def update_lead_note(lead_id: str, body: NoteUpdate, user: dict = Depends(get_current_user)):
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    with get_conn() as conn:
        biz_id = _get_lead_business(conn, lid)
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE leads SET notes=%s WHERE id=%s RETURNING id",
                (body.note.strip() or None, lid),
            )
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail="lead not found")
        conn.commit()

    return {"lead_id": str(lid), "note": body.note.strip()}


# ── Lead Timeline ─────────────────────────────────────────────────────────────

@router.get("/leads/{lead_id}/timeline")
def get_lead_timeline(lead_id: str, user: dict = Depends(get_current_user)):
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    with get_conn() as conn:
        biz_id = _get_lead_business(conn, lid)
        _assert_biz_owner(conn, biz_id, user["sub"])
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.id, l.primary_phone, l.name, l.source, l.created_at, l.notes,
                       COALESCE(p.state, 'NEW') AS state,
                       p.acknowledged_at, p.completed_at, p.paused_until,
                       COALESCE(p.unsubscribed, false)
                FROM leads l
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.id=%s
                """,
                (lid,),
            )
            lead_row = cur.fetchone()
            if not lead_row:
                raise HTTPException(status_code=404, detail="lead not found")

            cur.execute(
                """
                SELECT id, event_type, created_at, payload
                FROM events
                WHERE lead_id=%s
                  -- each incoming text also saves LEAD_REPLIED or LEAD_UNSUBSCRIBED
                  AND event_type <> 'INBOUND_SMS_RECEIVED'
                ORDER BY id ASC
                """,
                (lid,),
            )
            events = cur.fetchall()

            cur.execute(
                """
                SELECT id, task_type, status, due_at, created_at
                FROM tasks WHERE lead_id=%s ORDER BY due_at ASC
                """,
                (lid,),
            )
            tasks = cur.fetchall()

    (lead_id_db, phone, name, source, created_at, notes,
     state, acked_at, completed_at, paused_until, unsubscribed) = lead_row

    timeline = []

    timeline.append({
        "kind": "lead_created",
        "label": f"Lead created via {source.replace('_', ' ')}",
        "timestamp": created_at.isoformat() if created_at else None,
    })

    EVENT_LABELS = {
        "ACK_SENT": "Acknowledgement sent",
        "FOLLOWUP_1_SENT": "Follow-up 1 sent",
        "FOLLOWUP_2_SENT": "Follow-up 2 sent",
        "FOLLOWUP_3_SENT": "Follow-up 3 sent",
        "REVIEW_SENT": "Review request sent",
        "JOB_COMPLETED": "Job marked complete",
        "LEAD_REPLIED": "Lead replied",
        "LEAD_UNSUBSCRIBED": "Lead unsubscribed",
        "SMS_FAILED": "SMS send failed",
    }

    for (eid, event_type, ts, payload) in events:
        label = EVENT_LABELS.get(event_type, event_type.replace("_", " ").title())
        timeline.append({
            "kind": "event",
            "label": label,
            "event_type": event_type,
            "timestamp": ts.isoformat() if ts else None,
        })

    for (tid, task_type, status, due_at, ts) in tasks:
        if status == "OVERDUE":
            label = f"Task overdue: {task_type.replace('_', ' ').title()}"
            timeline.append({
                "kind": "task_overdue",
                "label": label,
                "timestamp": due_at.isoformat() if due_at else None,
            })

    timeline.sort(key=lambda x: x["timestamp"] or "")

    return {
        "lead": {
            "id": str(lead_id_db),
            "phone": phone,
            "name": name,
            "source": source,
            "notes": notes,
            "state": state,
            "unsubscribed": unsubscribed,
            "acknowledged_at": acked_at.isoformat() if acked_at else None,
            "completed_at": completed_at.isoformat() if completed_at else None,
            "paused_until": paused_until.isoformat() if paused_until else None,
        },
        "timeline": timeline,
    }
