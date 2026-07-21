from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID
import psycopg

from app.integrations.twilio_sms import TwilioSmsProvider
from app.services.event_store import EventStore
from app.settings import settings

# Explicit mapping from outbox `purpose` value to the event_type suffix used when
# recording a *_SENT event.  Any purpose not listed here is passed through as-is
# so future purposes work without code changes.
#
# The old approach used chained str.replace() calls which would misfire on
# "FOLLOWUP_10" → "FOLLOWUP_0" because "_1" appears inside "_10".
_PURPOSE_TO_EVENT_TYPE: dict[str, str] = {
    "FOLLOWUP_1": "FOLLOWUP",
    "FOLLOWUP_2": "FOLLOWUP",
    "FOLLOWUP_3": "FOLLOWUP",
    "FOLLOWUP_4": "FOLLOWUP",
    "FOLLOWUP_5": "FOLLOWUP",
    "FOLLOWUP_6": "FOLLOWUP",
    "FOLLOWUP_7": "FOLLOWUP",
    "FOLLOWUP_8": "FOLLOWUP",
    "FOLLOWUP_9": "FOLLOWUP",
    "FOLLOWUP_10": "FOLLOWUP",
}


class OutboxSender:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.provider = TwilioSmsProvider()

    def send_one(self, outbox_id: UUID) -> bool:
        """Send a single specific outbox message by its row ID.

        Returns True if the message was dispatched (or was already SENT),
        False if the row was not found.  This is the preferred path for
        manual SMS sends where the caller already holds the outbox_id,
        because it avoids the race condition in send_batch() where the
        oldest PENDING message might be picked up rather than the one
        just inserted.
        """
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, business_id, lead_id, to_phone, body, purpose
                FROM sms_outbox
                WHERE id = %s
                  AND status IN ('PENDING', 'FAILED')
                FOR UPDATE SKIP LOCKED
                """,
                (outbox_id,),
            )
            row = cur.fetchone()

        if not row:
            return False

        row_id = UUID(str(row[0]))
        business_id = UUID(str(row[1]))
        lead_id = UUID(str(row[2])) if row[2] else None
        to_phone = row[3]
        body = row[4]
        purpose = row[5]

        with self.conn.cursor() as cur:
            cur.execute("SELECT sms_number FROM businesses WHERE id=%s", (business_id,))
            biz_row = cur.fetchone()
        from_phone = biz_row[0] if biz_row else settings.twilio_from_number

        store = EventStore(self.conn)

        try:
            res = self.provider.send_sms(to_phone=to_phone, from_phone=from_phone, body=body)
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sms_outbox
                    SET status='SENT', provider_msg_id=%s, sent_at=now(), last_error=NULL
                    WHERE id=%s
                    """,
                    (res.provider_msg_id, row_id),
                )

            if lead_id:
                event_prefix = _PURPOSE_TO_EVENT_TYPE.get(purpose, purpose)
                store.append_event(
                    business_id=business_id,
                    lead_id=lead_id,
                    event_type=f"{event_prefix}_SENT",
                    idempotency_key=f"sms_sent:{row_id}",
                    payload={"purpose": purpose, "to": to_phone, "provider_msg_id": res.provider_msg_id},
                )

            self.conn.commit()

        except Exception as e:
            with self.conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sms_outbox
                    SET status='FAILED', last_error=%s
                    WHERE id=%s
                    """,
                    (str(e), row_id),
                )

            if lead_id:
                store.append_event(
                    business_id=business_id,
                    lead_id=lead_id,
                    event_type="SMS_FAILED",
                    idempotency_key=f"sms_failed:{row_id}",
                    payload={"purpose": purpose, "to": to_phone, "error": str(e)},
                )

            self.conn.commit()

        return True

    def send_batch(self, limit: int = 25) -> int:
        now = datetime.now(timezone.utc)
        sent_count = 0

        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, business_id, lead_id, to_phone, body, purpose
                FROM sms_outbox
                WHERE status IN ('PENDING','FAILED')
                ORDER BY created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

        # Cache business sms_numbers for this batch
        _biz_sms: dict[UUID, str] = {}

        def _get_from_phone(biz_id: UUID) -> str:
            if biz_id not in _biz_sms:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT sms_number FROM businesses WHERE id=%s", (biz_id,))
                    r = cur.fetchone()
                _biz_sms[biz_id] = r[0] if r else settings.twilio_from_number
            return _biz_sms[biz_id]

        for row in rows:
            outbox_id = UUID(str(row[0]))
            business_id = UUID(str(row[1]))
            lead_id = UUID(str(row[2])) if row[2] else None
            to_phone = row[3]
            body = row[4]
            purpose = row[5]
            from_phone = _get_from_phone(business_id)

            store = EventStore(self.conn)

            try:
                res = self.provider.send_sms(to_phone=to_phone, from_phone=from_phone, body=body)
                with self.conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE sms_outbox
                        SET status='SENT', provider_msg_id=%s, sent_at=now(), last_error=NULL
                        WHERE id=%s
                        """,
                        (res.provider_msg_id, outbox_id),
                    )

                # Emit *_SENT event (idempotent per outbox id)
                if lead_id:
                    # Map purpose → canonical event prefix using the explicit dict;
                    # fall back to the raw purpose string for any unlisted value.
                    event_prefix = _PURPOSE_TO_EVENT_TYPE.get(purpose, purpose)
                    store.append_event(
                        business_id=business_id,
                        lead_id=lead_id,
                        event_type=f"{event_prefix}_SENT",
                        idempotency_key=f"sms_sent:{outbox_id}",
                        payload={"purpose": purpose, "to": to_phone, "provider_msg_id": res.provider_msg_id},
                    )

                self.conn.commit()
                sent_count += 1

            except Exception as e:
                with self.conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE sms_outbox
                        SET status='FAILED', last_error=%s
                        WHERE id=%s
                        """,
                        (str(e), outbox_id),
                    )

                if lead_id:
                    store.append_event(
                        business_id=business_id,
                        lead_id=lead_id,
                        event_type="SMS_FAILED",
                        idempotency_key=f"sms_failed:{outbox_id}",
                        payload={"purpose": purpose, "to": to_phone, "error": str(e)},
                    )

                self.conn.commit()

        return sent_count
