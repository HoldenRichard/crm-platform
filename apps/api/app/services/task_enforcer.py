from __future__ import annotations

from datetime import datetime, timezone, timedelta
from uuid import UUID, uuid4

import psycopg

from app.domain.obligations import obligations_for_event

# A sent text closes the task it was sent for: purpose FOLLOWUP_2 closes FOLLOWUP_2_DUE.
SATISFYING_EVENTS = {"ACK_SENT", "FOLLOWUP_SENT", "REVIEW_SENT"}

SOURCE_LABELS: dict[str, str] = {
    "missed_call": "missed call",
    "web_form": "web form",
    "inbound_sms": "inbound SMS",
    "sms_reply": "SMS reply",
}


class TaskEnforcer:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def on_event(
        self,
        business_id: UUID,
        lead_id: UUID,
        event_id: int,
        event_type: str,
        payload: dict,
        now: datetime,
    ) -> None:
        now = now.astimezone(timezone.utc)

        if event_type in SATISFYING_EVENTS:
            self._satisfy_open_tasks(business_id, lead_id, f"{payload['purpose']}_DUE", event_id)

        created_tasks = []
        for ob in obligations_for_event(event_type, now):
            task_id = self._create_task(
                business_id,
                lead_id,
                ob.task_type,
                ob.due_at,
                created_by_event_id=event_id,
            )
            created_tasks.append((ob.task_type, task_id))

        # After LEAD_INGESTED: notify owner with the ACK_DUE task ref
        if event_type == "LEAD_INGESTED":
            ack_task_id = next(
                (tid for ttype, tid in created_tasks if ttype == "ACK_DUE"),
                None,
            )
            self._notify_owner_new_lead(
                business_id=business_id,
                lead_id=lead_id,
                ack_task_id=ack_task_id,
            )

    def satisfy_task_type(self, business_id: UUID, lead_id: UUID, task_type: str, satisfied_by_event_id: int) -> None:
        self._satisfy_open_tasks(business_id, lead_id, task_type, satisfied_by_event_id)

    def _create_task(
        self,
        business_id: UUID,
        lead_id: UUID,
        task_type: str,
        due_at,
        created_by_event_id: int,
    ) -> UUID:
        """One open task per type and lead: a second missed call must not double the follow-ups."""
        task_id = uuid4()
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM tasks WHERE lead_id=%s AND task_type=%s AND status='OPEN' LIMIT 1",
                (lead_id, task_type),
            )
            row = cur.fetchone()
            if row:
                return row[0]
            cur.execute(
                """
                INSERT INTO tasks (id, business_id, lead_id, task_type, due_at, status, created_by_event_id)
                VALUES (%s, %s, %s, %s, %s, 'OPEN', %s)
                ON CONFLICT DO NOTHING
                """,
                (task_id, business_id, lead_id, task_type, due_at, created_by_event_id),
            )
        return task_id

    def _notify_owner_new_lead(
        self,
        business_id: UUID,
        lead_id: UUID,
        ack_task_id: UUID | None,
    ) -> None:
        """Queue an SMS to the business owner alerting them of a new lead."""
        from app.services.messaging import MessagingService

        # Fetch owner phone and lead details
        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT owner_phone FROM businesses WHERE id=%s",
                (business_id,),
            )
            biz_row = cur.fetchone()

        if not biz_row or not biz_row[0]:
            return

        owner_phone = biz_row[0]

        with self.conn.cursor() as cur:
            cur.execute(
                "SELECT primary_phone, source FROM leads WHERE id=%s AND business_id=%s",
                (lead_id, business_id),
            )
            lead_row = cur.fetchone()

        if not lead_row:
            return

        phone, source = lead_row
        source_label = SOURCE_LABELS.get(source, source.replace("_", " "))
        task_ref = str(ack_task_id)[:8] if ack_task_id else "????????"

        body = (
            f"New lead from {source_label}: {phone}. "
            f"We sent them an acknowledgement. "
            f"Reply: DONE {task_ref} when job is done, SNOOZE {task_ref} to pause follow-ups."
        )

        m = MessagingService(self.conn)
        m.queue_sms(
            business_id=business_id,
            lead_id=lead_id,
            to_phone=owner_phone,
            body=body,
            purpose="LEAD_NOTIFY",
            idempotency_key=f"lead_notify:{lead_id}",
        )

    def _satisfy_open_tasks(
        self,
        business_id: UUID,
        lead_id: UUID,
        task_type: str | None,
        satisfied_by_event_id: int,
    ) -> None:
        if not task_type:
            return

        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET status='SATISFIED',
                    satisfied_by_event_id=%s,
                    updated_at=now()
                WHERE business_id=%s
                  AND lead_id=%s
                  AND task_type=%s
                  AND status IN ('OPEN', 'OVERDUE')
                """,
                (satisfied_by_event_id, business_id, lead_id, task_type),
            )

    def scan_and_mark_overdue(self, now: datetime) -> list[dict]:
        """
        OPEN -> OVERDUE, set overdue_at deterministically (tick timestamp).
        """
        now = now.astimezone(timezone.utc)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET status='OVERDUE',
                    overdue_at=COALESCE(overdue_at, %s),
                    updated_at=now()
                WHERE status='OPEN'
                  AND due_at <= %s
                  AND (snoozed_until IS NULL OR snoozed_until <= %s)
                RETURNING id, business_id, lead_id, task_type, due_at, overdue_at
                """,
                (now, now, now),
            )
            rows = cur.fetchall()

        return [
            {
                "task_id": str(r[0]),
                "business_id": str(r[1]),
                "lead_id": str(r[2]),
                "task_type": r[3],
                "due_at": r[4].isoformat() if r[4] else None,
                "overdue_at": r[5].isoformat() if r[5] else None,
            }
            for r in rows
        ]

    @staticmethod
    def compute_eligible_escalation_level(overdue_at: datetime, now: datetime) -> int:
        now = now.astimezone(timezone.utc)
        overdue_at = overdue_at.astimezone(timezone.utc)
        elapsed = now - overdue_at
        if elapsed >= timedelta(hours=72):
            return 3
        if elapsed >= timedelta(hours=24):
            return 2
        return 1

    def get_overdue_tasks_candidate_for_escalation(self, now: datetime, limit: int = 500) -> list[dict]:
        now = now.astimezone(timezone.utc)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, business_id, lead_id, task_type, due_at, overdue_at, alerted_level, last_alerted_at
                FROM tasks
                WHERE status='OVERDUE'
                  AND overdue_at IS NOT NULL
                  AND (
                        (NOW() - overdue_at >= INTERVAL '72 hours' AND alerted_level < 3)
                     OR (NOW() - overdue_at >= INTERVAL '24 hours' AND alerted_level < 2)
                     OR (alerted_level < 1)
                  )
                ORDER BY overdue_at ASC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

        return [
            {
                "task_id": str(r[0]),
                "business_id": str(r[1]),
                "lead_id": str(r[2]),
                "task_type": r[3],
                "due_at": r[4].isoformat() if r[4] else None,
                "overdue_at": r[5].isoformat() if r[5] else None,
                "alerted_level": int(r[6]) if r[6] is not None else 0,
                "last_alerted_at": r[7].isoformat() if r[7] else None,
            }
            for r in rows
        ]

    def mark_task_escalation_alerted(self, task_id: UUID, level: int, now: datetime) -> bool:
        """
        Monotonic marker: alerted_level only increases; prevents repeats.
        """
        if level < 1 or level > 3:
            raise ValueError(f"invalid escalation level: {level}")

        now = now.astimezone(timezone.utc)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET alerted_level=%s,
                    last_alerted_at=%s,
                    alerted_at=COALESCE(alerted_at, %s),
                    updated_at=now()
                WHERE id=%s
                  AND status='OVERDUE'
                  AND alerted_level < %s
                """,
                (level, now, now, task_id, level),
            )
            return cur.rowcount == 1

    def mark_task_alerted_once(self, task_id: UUID, now: datetime) -> bool:
        return self.mark_task_escalation_alerted(task_id=task_id, level=1, now=now)

    def resolve_task(self, task_id: UUID, now: datetime, reason: str = "MANUAL") -> dict | None:
        now = now.astimezone(timezone.utc)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET status='RESOLVED',
                    resolved_at=%s,
                    resolved_reason=%s,
                    updated_at=now()
                WHERE id=%s
                RETURNING id, business_id, lead_id, task_type
                """,
                (now, reason, task_id),
            )
            row = cur.fetchone()

        if not row:
            return None

        return {
            "task_id": str(row[0]),
            "business_id": str(row[1]),
            "lead_id": str(row[2]),
            "task_type": row[3],
        }

    def snooze_task_24h(self, task_id: UUID, now: datetime) -> dict | None:
        """
        Snoozing resets escalation eligibility.
        """
        now = now.astimezone(timezone.utc)
        snoozed_until = now + timedelta(hours=24)

        with self.conn.cursor() as cur:
            cur.execute(
                """
                UPDATE tasks
                SET status='OPEN',
                    due_at=%s,
                    snoozed_until=%s,
                    overdue_at=NULL,
                    alerted_level=0,
                    last_alerted_at=NULL,
                    alerted_at=NULL,
                    updated_at=now()
                WHERE id=%s
                RETURNING id, business_id, lead_id, task_type, due_at
                """,
                (snoozed_until, snoozed_until, task_id),
            )
            row = cur.fetchone()

        if not row:
            return None

        return {
            "task_id": str(row[0]),
            "business_id": str(row[1]),
            "lead_id": str(row[2]),
            "task_type": row[3],
            "snoozed_until": row[4].isoformat() if row[4] else None,
        }
