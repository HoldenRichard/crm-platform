from __future__ import annotations
from uuid import UUID, uuid4
import psycopg


def has_opted_out(conn: psycopg.Connection, business_id: UUID, phone: str) -> bool:
    """
    True once this person has texted STOP to this business, under any of their leads.
    Reads the event itself, not the projection, so it holds the moment STOP arrives.
    Compares the last 10 digits because web forms may omit the country code.
    """
    return conn.execute(
        """
        SELECT 1
        FROM events e
        JOIN leads l ON l.id = e.lead_id
        WHERE l.business_id = %s
          AND e.event_type = 'LEAD_UNSUBSCRIBED'
          AND right(regexp_replace(l.primary_phone, '[^0-9]', '', 'g'), 10)
            = right(regexp_replace(%s, '[^0-9]', '', 'g'), 10)
        LIMIT 1
        """,
        (business_id, phone),
    ).fetchone() is not None


class MessagingService:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def queue_sms(
        self,
        business_id: UUID,
        lead_id: UUID | None,
        to_phone: str,
        body: str,
        purpose: str,
        idempotency_key: str,
    ) -> UUID:
        """Queue a text. If this key was used before, returns the first text's id."""
        outbox_id = uuid4()
        with self.conn.cursor() as cur:
            cur.execute(
                '''
                INSERT INTO sms_outbox (id, business_id, lead_id, to_phone, body, purpose, idempotency_key, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'PENDING')
                ON CONFLICT (business_id, idempotency_key) DO NOTHING
                ''',
                (outbox_id, business_id, lead_id, to_phone, body, purpose, idempotency_key),
            )
            cur.execute(
                "SELECT id FROM sms_outbox WHERE business_id=%s AND idempotency_key=%s",
                (business_id, idempotency_key),
            )
            return cur.fetchone()[0]
