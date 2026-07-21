from __future__ import annotations
from uuid import UUID, uuid4
import psycopg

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
        return outbox_id
