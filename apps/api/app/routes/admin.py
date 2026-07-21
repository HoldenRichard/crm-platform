from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from uuid import UUID
from datetime import datetime, timezone

from app.auth import get_current_user
from app.db.session import get_conn
from app.services.event_store import EventStore
from app.services.queue import enqueue_process_lead

router = APIRouter(prefix="/admin", tags=["admin"])

# NOTE: GET /admin/failures/{business_id} lives in failures_ui.py (more complete version)
# NOTE: GET /admin/leads/{lead_id}/timeline lives in failures_ui.py
# NOTE: POST /admin/tasks/{task_id}/resolve and /snooze live in failures_ui.py


def _assert_lead_owner(conn, lead_id: UUID, kinde_sub: str) -> str:
    """Returns business_id if the lead belongs to a business owned by this user. Raises 403 otherwise."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT l.business_id FROM leads l
            JOIN businesses b ON b.id = l.business_id
            WHERE l.id = %s AND b.kinde_user_id = %s
            """,
            (lead_id, kinde_sub),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=403, detail="Access denied")
    return str(row[0])


@router.post("/leads/{lead_id}/complete")
def mark_job_completed(lead_id: str, user: dict = Depends(get_current_user)):
    """
    Manual job completion trigger.
    This is the ONLY way jobs complete in v1.
    """
    try:
        lid = UUID(lead_id)
    except Exception:
        raise HTTPException(status_code=400, detail="invalid lead_id")

    now = datetime.now(timezone.utc)

    with get_conn() as conn:
        business_id = _assert_lead_owner(conn, lid, user["sub"])

        store = EventStore(conn)
        event_id = store.append_event(
            business_id=UUID(business_id),
            lead_id=lid,
            event_type="JOB_COMPLETED",
            idempotency_key=f"job_completed:{lead_id}",
            payload={},
        )
        conn.commit()

    enqueue_process_lead(business_id, str(lead_id))
    return {"ok": True, "event_id": event_id}
