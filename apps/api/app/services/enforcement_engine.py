from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID
import psycopg

from app.domain.business_hours import within_business_hours
from app.services.event_store import EventStore
from app.services.messaging import MessagingService, has_opted_out
from app.services.task_enforcer import TaskEnforcer

# Follow-ups held overnight come due together. Keep them at least this far apart.
FOLLOWUP_MIN_GAP = timedelta(hours=3)


class EnforcementEngine:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    # -----------------------------
    # Public API used by worker tick
    # -----------------------------

    def _get_template(self, business_id: UUID, purpose: str, default: str) -> str:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT body FROM sms_templates WHERE business_id=%s AND purpose=%s",
                (business_id, purpose)
            )
            row = cur.fetchone()
        return row[0] if row else default

    def queue_ack_if_due(self, business_id: UUID, lead_id: UUID, now: datetime, task_id: UUID) -> None:
        """
        ACK is unconditional (24/7). This preserves the "immediate ack" guarantee.
        """
        lead = self._get_lead(business_id, lead_id)
        if not lead:
            return

        msg = self._get_template(
            business_id,
            "ACK",
            "Got it — we’ll reach out shortly. If urgent, reply here.",
        )
        self._queue_sms_and_event(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=lead["lead_phone"],
            body=msg,
            purpose="ACK",
            idempotency_suffix=str(task_id),
        )

    def queue_followup_if_due(
        self,
        business_id: UUID,
        lead_id: UUID,
        now: datetime,
        followup_n: int,
        task_id: UUID,
    ) -> None:
        lead = self._get_lead(business_id, lead_id)
        if not lead:
            return

        if lead["state"] in ("COMPLETED", "DONE"):
            TaskEnforcer(self.conn).resolve_task(task_id, now, reason="JOB_COMPLETED")
            return

        if lead["paused_until"] and now < lead["paused_until"]:
            self._reschedule_task(task_id, lead["paused_until"])
            return

        last = self._last_followup_at(lead_id)
        if last and now < last + FOLLOWUP_MIN_GAP:
            self._reschedule_task(task_id, last + FOLLOWUP_MIN_GAP)
            return

        decision = within_business_hours(now, lead["timezone"])
        if not decision.can_send_now:
            # Critical fix: do not stall indefinitely outside hours.
            if decision.next_send_at_utc is not None:
                self._reschedule_task(task_id, decision.next_send_at_utc)
            return

        msg = self._get_template(
            business_id,
            "FOLLOWUP",
            "Quick follow-up — do you still need help with this?",
        )
        self._queue_sms_and_event(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=lead["lead_phone"],
            body=msg,
            purpose=f"FOLLOWUP_{followup_n}",
            idempotency_suffix=str(task_id),
        )

    def queue_review_if_due(self, business_id: UUID, lead_id: UUID, now: datetime, task_id: UUID) -> None:
        lead = self._get_lead(business_id, lead_id)
        if not lead:
            return

        decision = within_business_hours(now, lead["timezone"])
        if not decision.can_send_now:
            # Critical fix: do not stall indefinitely outside hours.
            if decision.next_send_at_utc is not None:
                self._reschedule_task(task_id, decision.next_send_at_utc)
            return

        msg = self._get_template(
            business_id,
            "REVIEW",
            "Thanks again — if you have 30 seconds, we’d really appreciate a Google review.",
        )
        self._queue_sms_and_event(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=lead["lead_phone"],
            body=msg,
            purpose="REVIEW",
            idempotency_suffix=str(task_id),
        )

    def alert_owner(self, business_id: UUID, lead_id: UUID, task_id: str, task_type: str) -> None:
        """
        Backward-compatible: "alert once" becomes escalation level 1.
        """
        self.alert_owner_escalation(
            business_id=business_id,
            lead_id=lead_id,
            task_id=task_id,
            task_type=task_type,
            level=1,
        )

    def alert_owner_escalation(
        self,
        business_id: UUID,
        lead_id: UUID,
        task_id: str,
        task_type: str,
        level: int,
    ) -> None:
        """
        Deterministic, idempotent escalation alert.
          - Never repeats at same level.
          - Action-forcing copy.
          - Includes task ref for owner SMS acknowledgement.

        Owner must reply:
          DONE <ref>
          SNOOZE <ref>
        """
        if level not in (1, 2, 3):
            return

        biz = self._get_business(business_id)
        if not biz:
            return

        task_ref = str(task_id)[:8]
        store = EventStore(self.conn)

        # Idempotent per escalation level
        store.append_event(
            business_id=business_id,
            lead_id=lead_id,
            event_type="ALERT_RAISED",
            idempotency_key=f"alert:{task_id}:lvl:{level}",
            payload={"task_type": task_type, "level": int(level), "task_ref": task_ref},
        )

        action_line = self._owner_action_line(task_type)
        msg = self._format_owner_alert(level=level, task_type=task_type, task_ref=task_ref, action_line=action_line)

        m = MessagingService(self.conn)
        m.queue_sms(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=biz["owner_phone"],
            body=msg,
            purpose=f"ALERT_L{level}",
            idempotency_key=f"alert_sms:{task_id}:lvl:{level}",
        )

    # -----------------------------
    # Internals
    # -----------------------------

    def _format_owner_alert(self, *, level: int, task_type: str, task_ref: str, action_line: str) -> str:
        """
        Action-forcing, deterministic copy.
        """
        if level == 1:
            header = "ALERT (L1/3): obligation overdue."
            urgency = ""
        elif level == 2:
            header = "URGENT (L2/3): obligation still overdue after 24h."
            urgency = "Customer likely lost if not handled."
        else:
            header = "FINAL (L3/3): obligation overdue 72h. No more alerts after this."
            urgency = "This will not alert again."

        lines = [
            header,
            f"Type: {task_type}",
            f"Ref: {task_ref}",
            action_line,
        ]
        if urgency:
            lines.append(urgency)
        lines.append(f"Reply: DONE {task_ref}  or  SNOOZE {task_ref}")

        return " ".join([x for x in lines if x])

    def _owner_action_line(self, task_type: str) -> str:
        """
        Deterministic instruction tied to obligation type.
        """
        if task_type == "ACK_DUE":
            return "Action: respond to the new lead now."
        if task_type.startswith("FOLLOWUP_"):
            return "Action: follow up with the lead now."
        if task_type == "REVIEW_DUE":
            return "Action: mark job complete and ensure review request goes out."
        return "Action: handle the obligation now."

    def _last_followup_at(self, lead_id: UUID) -> datetime | None:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT max(created_at) FROM sms_outbox WHERE lead_id=%s AND purpose LIKE 'FOLLOWUP_%%'",
                (lead_id,),
            )
            return cur.fetchone()[0]

    def _reschedule_task(self, task_id: UUID, next_send_at_utc: datetime) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET due_at=%s, updated_at=now()
                WHERE id=%s AND status='OPEN'
                """,
                (next_send_at_utc, task_id),
            )

    def _queue_sms_and_event(
        self,
        business_id: UUID,
        lead_id: UUID,
        to_phone: str,
        body: str,
        purpose: str,
        idempotency_suffix: str,
    ) -> None:
        if has_opted_out(self.conn, business_id, to_phone):
            TaskEnforcer(self.conn).resolve_task(
                UUID(idempotency_suffix), datetime.now(timezone.utc), reason="UNSUBSCRIBED"
            )
            return

        store = EventStore(self.conn)
        m = MessagingService(self.conn)

        store.append_event(
            business_id=business_id,
            lead_id=lead_id,
            event_type=f"{purpose}_QUEUED",
            idempotency_key=f"{purpose.lower()}_queued:{idempotency_suffix}",
            payload={},
        )
        m.queue_sms(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=to_phone,
            body=body,
            purpose=purpose,
            idempotency_key=f"outbox:{purpose}:{idempotency_suffix}",
        )

    def _get_business(self, business_id: UUID) -> dict | None:
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT owner_phone, timezone FROM businesses WHERE id=%s",
                (business_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {"owner_phone": row[0], "timezone": row[1]}

    def _get_lead(self, business_id: UUID, lead_id: UUID) -> dict | None:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.primary_phone, b.timezone, p.paused_until, p.state
                FROM leads l
                JOIN businesses b ON b.id = l.business_id
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.business_id=%s AND l.id=%s
                """,
                (business_id, lead_id),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "lead_phone": row[0],
                "timezone": row[1],
                "paused_until": row[2],
                "state": row[3],
            }
