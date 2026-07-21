from __future__ import annotations
import json
from typing import Any, Dict, List, Tuple
from uuid import UUID
import psycopg

class EventStore:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def append_event(
        self,
        business_id: UUID,
        lead_id: UUID,
        event_type: str,
        idempotency_key: str,
        payload: Dict[str, Any] | None = None,
    ) -> int:
        payload = payload or {}
        with self.conn.cursor() as cur:
            cur.execute(
                '''
                INSERT INTO events (business_id, lead_id, event_type, idempotency_key, payload)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (business_id, idempotency_key) DO NOTHING
                RETURNING id
                ''',
                (business_id, lead_id, event_type, idempotency_key, json.dumps(payload)),
            )
            row = cur.fetchone()
            if row:
                return int(row[0])

            cur.execute(
                "SELECT id FROM events WHERE business_id=%s AND idempotency_key=%s",
                (business_id, idempotency_key),
            )
            return int(cur.fetchone()[0])

    def append_task_escalation_event(
        self,
        *,
        business_id: UUID,
        lead_id: UUID,
        task_id: UUID,
        level: int,
        event_type: str,
        payload: Dict[str, Any] | None = None,
    ) -> int:
        """
        Standardized helper for escalation events.

        Idempotency key format:
          task:{task_id}:escalation:{level}:{event_type}
        """
        idem = f"task:{task_id}:escalation:{int(level)}:{event_type}"
        base_payload = payload or {}
        base_payload.setdefault("task_id", str(task_id))
        base_payload.setdefault("level", int(level))
        return self.append_event(
            business_id=business_id,
            lead_id=lead_id,
            event_type=event_type,
            idempotency_key=idem,
            payload=base_payload,
        )

    def get_events_after(self, lead_id: UUID, after_event_id: int) -> List[Tuple[int, str, dict]]:
        with self.conn.cursor() as cur:
            cur.execute(
                '''
                SELECT id, event_type, payload
                FROM events
                WHERE lead_id=%s AND id > %s
                ORDER BY id ASC
                ''',
                (lead_id, after_event_id),
            )
            return [(int(r[0]), r[1], r[2]) for r in cur.fetchall()]
