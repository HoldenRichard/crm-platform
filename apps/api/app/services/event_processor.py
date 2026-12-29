from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

import psycopg

from app.domain.lead_states import reduce_state, Event as DomEvent
from app.services.task_enforcer import TaskEnforcer


class EventProcessor:
    """
    Projection builder:
    - Replays events deterministically into a derived lead state.
    - Maintains an append-only event log as the source of truth.
    - Updates a derived lead_projection row (idempotent via last_event_id).
    """

    def __init__(self, conn: psycopg.Connection, task_enforcer: TaskEnforcer):
        self.conn = conn
        self.task_enforcer = task_enforcer

    def process_lead(self, business_id: UUID, lead_id: UUID) -> None:
        now = datetime.now(timezone.utc)

        # Per-lead serialization for at-least-once processing
        with self.conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(hashtext(%s))", (str(lead_id),))

        try:
            last_event_id = self._get_last_event_id(lead_id)
            new_events = self._fetch_events(lead_id, last_event_id)
            if not new_events:
                return

            all_events = self._fetch_events(lead_id, 0)
            dom_events = [DomEvent(id=e["id"], type=e["event_type"]) for e in all_events]
            state = reduce_state(dom_events).value

            newest_id = new_events[-1]["id"]

            # Update derived projection from new events only (sticky fields preserved in upsert)
            self._upsert_projection(
                business_id=business_id,
                lead_id=lead_id,
                state=state,
                last_event_id=newest_id,
                now=now,
                new_events=new_events,
            )

            # Generate obligations based on new events
            for e in new_events:
                self.task_enforcer.on_event(business_id, lead_id, e["id"], e["event_type"], e["payload"], now)

            self.conn.commit()
        finally:
            with self.conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(hashtext(%s))", (str(lead_id),))

    def _get_last_event_id(self, lead_id: UUID) -> int:
        with self.conn.cursor() as cur:
            cur.execute("SELECT last_event_id FROM lead_projection WHERE lead_id=%s", (lead_id,))
            row = cur.fetchone()
            return int(row[0]) if row else 0

    def _fetch_events(self, lead_id: UUID, after_event_id: int) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, event_type, payload, created_at
                FROM events
                WHERE lead_id=%s AND id > %s
                ORDER BY id ASC
                """,
                (lead_id, after_event_id),
            )
            rows = cur.fetchall()
            return [{"id": int(r[0]), "event_type": r[1], "payload": r[2], "created_at": r[3]} for r in rows]

    def _upsert_projection(
        self,
        business_id: UUID,
        lead_id: UUID,
        state: str,
        last_event_id: int,
        now: datetime,
        new_events: list[dict],
    ) -> None:
        acked_at = None
        completed_at = None
        review_sent_at = None
        paused_until = None
        last_touch_at = now

        # Sticky flag: once unsubscribed, always unsubscribed
        unsubscribed = False

        for e in new_events:
            et = e["event_type"]

            if et == "ACK_SENT":
                acked_at = now
            elif et == "JOB_COMPLETED":
                completed_at = now
            elif et == "REVIEW_SENT":
                review_sent_at = now

            # Anything inbound/outbound that indicates activity counts as touch
            if et in ("ACK_SENT", "FOLLOWUP_SENT", "LEAD_REPLIED", "INBOUND_SMS_RECEIVED"):
                last_touch_at = now

            if et == "LEAD_REPLIED":
                paused_until = e["created_at"] + timedelta(hours=e["payload"]["pause_hours"])

            if et == "LEAD_UNSUBSCRIBED":
                unsubscribed = True

        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO lead_projection
                  (lead_id, business_id, state, last_event_id,
                   acknowledged_at, completed_at, review_sent_at,
                   last_touch_at, paused_until, unsubscribed, updated_at)
                VALUES
                  (%s, %s, %s, %s,
                   %s, %s, %s,
                   %s, %s, %s, now())
                ON CONFLICT (lead_id) DO UPDATE SET
                  state=EXCLUDED.state,
                  last_event_id=EXCLUDED.last_event_id,
                  acknowledged_at=COALESCE(lead_projection.acknowledged_at, EXCLUDED.acknowledged_at),
                  completed_at=COALESCE(lead_projection.completed_at, EXCLUDED.completed_at),
                  review_sent_at=COALESCE(lead_projection.review_sent_at, EXCLUDED.review_sent_at),
                  last_touch_at=EXCLUDED.last_touch_at,
                  paused_until=GREATEST(lead_projection.paused_until, EXCLUDED.paused_until),
                  unsubscribed=(lead_projection.unsubscribed OR EXCLUDED.unsubscribed),
                  updated_at=now()
                """,
                (
                    lead_id,
                    business_id,
                    state,
                    last_event_id,
                    acked_at,
                    completed_at,
                    review_sent_at,
                    last_touch_at,
                    paused_until,
                    unsubscribed,
                ),
            )
