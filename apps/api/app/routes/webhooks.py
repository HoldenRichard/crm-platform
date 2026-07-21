from __future__ import annotations

from fastapi import APIRouter, Request, HTTPException
from uuid import UUID
from datetime import datetime, timezone

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.db.session import get_conn
from app.integrations.twilio_sms import validate_twilio_signature
from app.services.event_store import EventStore
from app.services.lead_ingest import LeadIngestService
from app.services.outbox_sender import OutboxSender
from app.services.queue import enqueue_process_lead
from app.services.task_enforcer import TaskEnforcer
from app.services.messaging import MessagingService
from app.settings import settings

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# Module-level limiter — shares state with the one registered on app.state in main.py
# because slowapi resolves the limiter from the request's app.state at call time.
limiter = Limiter(key_func=get_remote_address)

STOP_WORDS = {"stop", "unsubscribe", "cancel", "end", "quit"}
REPLY_PAUSE_HOURS = 48


def _get_owner_phone(conn, business_id: UUID) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT owner_phone FROM businesses WHERE id=%s", (business_id,))
        row = cur.fetchone()
    return row[0] if row else None


def _find_task_by_ref(conn, business_id: UUID, task_ref: str) -> dict | None:
    """
    task_ref is the first 8 chars of the task UUID string.
    We match deterministically by prefix.
    """
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, lead_id, task_type, status
            FROM tasks
            WHERE business_id=%s
              AND LEFT(CAST(id AS TEXT), 8) = %s
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            (business_id, task_ref),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "task_id": str(row[0]),
        "lead_id": str(row[1]),
        "task_type": row[2],
        "status": row[3],
    }


def _parse_owner_command(body: str) -> tuple[str, str] | None:
    """
    Returns (command, task_ref) or None.
    Commands: DONE, SNOOZE
    """
    parts = body.strip().split()
    if len(parts) < 2:
        return None
    cmd = parts[0].strip().upper()
    ref = parts[1].strip()
    if cmd not in {"DONE", "SNOOZE"}:
        return None
    if len(ref) != 8:
        return None
    return cmd, ref


import re as _re

_E164_RE = _re.compile(r"^\+?[1-9]\d{6,14}$")


def _validate_phone(phone: str) -> str:
    """Strips whitespace and validates rough E.164 format. Raises 400 on invalid."""
    cleaned = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if not _E164_RE.match(cleaned):
        raise HTTPException(status_code=400, detail="invalid phone number format")
    return cleaned


@router.post("/webform/{business_id}")
@limiter.limit("10/minute")
async def webform_ingest(business_id: str, request: Request):
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="invalid JSON body")

    phone = payload.get("phone")
    if not phone:
        raise HTTPException(status_code=400, detail="phone is required")
    phone = _validate_phone(str(phone))

    submission_id = payload.get("submission_id")
    if not submission_id:
        raise HTTPException(status_code=400, detail="submission_id is required")
    # Limit submission_id length to prevent overly large idempotency keys
    submission_id = str(submission_id)[:200]

    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")
    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        ingest = LeadIngestService(conn)
        lead_id = ingest.get_or_create_lead(
            business_id=biz_id,
            phone=phone,
            name=payload.get("name"),
            source="web_form",
            now=now,
        )

        store = EventStore(conn)
        event_id = store.append_event(
            business_id=biz_id,
            lead_id=lead_id,
            event_type="LEAD_INGESTED",
            idempotency_key=f"webform:{submission_id}",
            payload={"source": "web_form", "raw": payload},
        )
        conn.commit()

    enqueue_process_lead(str(biz_id), str(lead_id))
    return {"lead_id": str(lead_id), "event_id": event_id}


@router.post("/sms/{business_id}")
async def inbound_sms(business_id: str, request: Request):
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    form = await request.form()

    # Validate Twilio signature in production.
    # Use APP_BASE_URL to reconstruct the canonical URL that Twilio signed —
    # str(request.url) is unreliable behind a reverse proxy (Railway/Render/etc.)
    # because it may reflect the internal HTTP URL rather than the public HTTPS URL.
    if settings.sms_provider != "stub":
        sig = request.headers.get("X-Twilio-Signature", "")
        # Build canonical URL: base url (e.g. https://app.railway.app) + path
        canonical_url = settings.app_base_url.rstrip("/") + str(request.url.path)
        if request.url.query:
            canonical_url += f"?{request.url.query}"
        if not validate_twilio_signature(canonical_url, dict(form), sig):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    from_phone = form.get("From")
    body = (form.get("Body") or "").strip()
    message_sid = form.get("MessageSid")

    if not from_phone or not message_sid:
        raise HTTPException(status_code=400, detail="invalid sms payload")

    now = datetime.now(timezone.utc)
    normalized = body.lower()

    with get_conn() as conn:
        owner_phone = _get_owner_phone(conn, biz_id)

        # -------------------------
        # Owner acknowledgement path
        # -------------------------
        if owner_phone and from_phone == owner_phone:
            parsed = _parse_owner_command(body)
            m = MessagingService(conn)

            if not parsed:
                # No valid ref -> no events, but respond with deterministic help.
                m.queue_sms(
                    business_id=biz_id,
                    lead_id=None,
                    to_phone=owner_phone,
                    body="Usage: DONE <ref> or SNOOZE <ref>. (Example: DONE a1b2c3d4)",
                    purpose="OWNER_HELP",
                    idempotency_key=f"owner_help:{message_sid}",
                )
                conn.commit()
                return {"ok": True}

            cmd, task_ref = parsed
            task = _find_task_by_ref(conn, biz_id, task_ref)
            if not task:
                m.queue_sms(
                    business_id=biz_id,
                    lead_id=None,
                    to_phone=owner_phone,
                    body=f"Ref {task_ref} not found. Reply DONE <ref> or SNOOZE <ref> using the ref in the alert.",
                    purpose="OWNER_ERROR",
                    idempotency_key=f"owner_err:{message_sid}",
                )
                conn.commit()
                return {"ok": True}

            lead_id = UUID(task["lead_id"])
            store = EventStore(conn)

            # Record inbound owner command against the lead that owns the task.
            store.append_event(
                business_id=biz_id,
                lead_id=lead_id,
                event_type="OWNER_COMMAND_RECEIVED",
                idempotency_key=f"owner_cmd:{message_sid}",
                payload={"body": body, "command": cmd, "task_ref": task_ref, "task_id": task["task_id"]},
            )

            enforcer = TaskEnforcer(conn)

            if cmd == "DONE":
                res = enforcer.resolve_task(UUID(task["task_id"]), now, reason="OWNER_SMS_DONE")
                if res:
                    store.append_event(
                        business_id=biz_id,
                        lead_id=lead_id,
                        event_type="TASK_RESOLVED",
                        idempotency_key=f"owner_done:{message_sid}",
                        payload={"task_id": task["task_id"], "task_type": task["task_type"]},
                    )
                    m.queue_sms(
                        business_id=biz_id,
                        lead_id=lead_id,
                        to_phone=owner_phone,
                        body=f"Resolved. Ref {task_ref}.",
                        purpose="OWNER_CONFIRM",
                        idempotency_key=f"owner_done_sms:{message_sid}",
                    )
                else:
                    m.queue_sms(
                        business_id=biz_id,
                        lead_id=lead_id,
                        to_phone=owner_phone,
                        body=f"No change. Task may already be resolved. Ref {task_ref}.",
                        purpose="OWNER_CONFIRM",
                        idempotency_key=f"owner_done_sms:{message_sid}",
                    )

            elif cmd == "SNOOZE":
                res = enforcer.snooze_task_24h(UUID(task["task_id"]), now)
                if res:
                    store.append_event(
                        business_id=biz_id,
                        lead_id=lead_id,
                        event_type="TASK_SNOOZED",
                        idempotency_key=f"owner_snooze:{message_sid}",
                        payload={"task_id": task["task_id"], "task_type": task["task_type"], "hours": 24},
                    )
                    m.queue_sms(
                        business_id=biz_id,
                        lead_id=lead_id,
                        to_phone=owner_phone,
                        body=f"Snoozed 24h. Ref {task_ref}.",
                        purpose="OWNER_CONFIRM",
                        idempotency_key=f"owner_snooze_sms:{message_sid}",
                    )
                else:
                    m.queue_sms(
                        business_id=biz_id,
                        lead_id=lead_id,
                        to_phone=owner_phone,
                        body=f"No change. Task may not be snoozable. Ref {task_ref}.",
                        purpose="OWNER_CONFIRM",
                        idempotency_key=f"owner_snooze_sms:{message_sid}",
                    )

            conn.commit()

            # Flush outbound queue (owner confirmations)
            with get_conn() as flush_conn:
                OutboxSender(flush_conn).send_batch()

            return {"ok": True}

        # -------------------------
        # Lead inbound SMS path
        # -------------------------
        ingest = LeadIngestService(conn)
        lead_id = ingest.get_or_create_lead(
            business_id=biz_id,
            phone=from_phone,
            name=None,
            source="sms_reply",
            now=now,
        )

        store = EventStore(conn)

        store.append_event(
            business_id=biz_id,
            lead_id=lead_id,
            event_type="INBOUND_SMS_RECEIVED",
            idempotency_key=f"sms:{message_sid}",
            payload={"body": body},
        )

        if normalized in STOP_WORDS:
            store.append_event(
                business_id=biz_id,
                lead_id=lead_id,
                event_type="LEAD_UNSUBSCRIBED",
                idempotency_key=f"sms:{message_sid}:stop",
                payload={"body": body},
            )
        else:
            store.append_event(
                business_id=biz_id,
                lead_id=lead_id,
                event_type="LEAD_REPLIED",
                idempotency_key=f"sms:{message_sid}:reply",
                payload={"body": body, "pause_hours": REPLY_PAUSE_HOURS},
            )

        conn.commit()

    enqueue_process_lead(str(biz_id), str(lead_id))

    # Flush any queued outbound messages (owner replies, confirmations)
    with get_conn() as conn:
        OutboxSender(conn).send_batch()

    return {"ok": True}


# ---------------------------------------------------------------------------
# Voice webhooks
# ---------------------------------------------------------------------------

TWIML_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Say>You've reached us. We're unavailable right now — we'll text you shortly. Leave a message after the tone, or just hang up and we'll reach out.</Say>
  <Record maxLength="60" playBeep="true"/>
  <Hangup/>
</Response>"""

MISSED_CALL_STATUSES = {"no-answer", "busy", "failed", "canceled"}


@router.post("/call/twiml/{business_id}")
async def call_twiml(business_id: str, request: Request):
    """Returns TwiML to greet caller, optionally record voicemail, and hang up."""
    try:
        UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    if settings.sms_provider != "stub":
        sig = request.headers.get("X-Twilio-Signature", "")
        form = await request.form()
        canonical_url = settings.app_base_url.rstrip("/") + str(request.url.path)
        if request.url.query:
            canonical_url += f"?{request.url.query}"
        if not validate_twilio_signature(canonical_url, dict(form), sig):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    from fastapi.responses import Response as FastAPIResponse
    return FastAPIResponse(content=TWIML_RESPONSE, media_type="application/xml")


@router.post("/call/status/{business_id}")
async def call_status(business_id: str, request: Request):
    """Handles Twilio call status callback; ingests missed calls as leads."""
    try:
        biz_id = UUID(business_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid business_id")

    form = await request.form()

    if settings.sms_provider != "stub":
        sig = request.headers.get("X-Twilio-Signature", "")
        canonical_url = settings.app_base_url.rstrip("/") + str(request.url.path)
        if request.url.query:
            canonical_url += f"?{request.url.query}"
        if not validate_twilio_signature(canonical_url, dict(form), sig):
            raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    call_status_val = (form.get("CallStatus") or "").lower()
    from_phone = form.get("From") or ""
    call_sid = form.get("CallSid") or ""

    if not from_phone or not call_sid:
        raise HTTPException(status_code=400, detail="invalid call payload")

    # Answered call — owner spoke with them, no lead needed
    if call_status_val not in MISSED_CALL_STATUSES:
        return {"ok": True}

    # Missed call — ingest lead and start ACK sequence
    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        ingest = LeadIngestService(conn)
        lead_id = ingest.get_or_create_lead(
            business_id=biz_id,
            phone=from_phone,
            name=None,
            source="missed_call",
            now=now,
        )

        store = EventStore(conn)
        store.append_event(
            business_id=biz_id,
            lead_id=lead_id,
            event_type="LEAD_INGESTED",
            idempotency_key=f"call:{call_sid}",
            payload={"source": "missed_call", "call_sid": call_sid},
        )
        conn.commit()

    enqueue_process_lead(str(biz_id), str(lead_id))
    return {"ok": True}
