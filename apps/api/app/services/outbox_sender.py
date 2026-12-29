from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID
import psycopg

from app.domain.business_hours import within_business_hours
from app.integrations.twilio_sms import TwilioSmsProvider
from app.services.event_store import EventStore
from app.services.messaging import has_opted_out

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

# Waits after a failed try: 1, 4, 16, then 64 minutes. After the last try the text stays FAILED.
MAX_ATTEMPTS = 5


class OutboxSender:
    """
    Sends queued texts, one per transaction, so a row stays locked until its result is saved.

    Delivery is at least once, not exactly once: if the process dies after the provider
    accepts a text but before that is saved, the text is sent again.
    """

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.provider = TwilioSmsProvider()

    def send_one(self, outbox_id: UUID) -> bool:
        """Send one text now, even if it failed before. False if it was already sent or is being sent."""
        return self._send_next("id = %s AND status IN ('PENDING', 'FAILED')", (outbox_id,)) is not None

    def send_batch(self, limit: int = 25) -> int:
        """Send up to `limit` waiting texts. Returns how many the provider accepted."""
        sent_count = 0
        for _ in range(limit):
            status = self._send_next(
                """
                status IN ('PENDING', 'FAILED') AND attempts < %s
                AND (next_attempt_at IS NULL OR next_attempt_at <= now())
                """,
                (MAX_ATTEMPTS,),
            )
            if status is None:
                break
            sent_count += status == "SENT"
        return sent_count

    def _send_next(self, where: str, params: tuple) -> str | None:
        """Lock and handle the oldest matching text. Returns its new status, or None if there is none."""
        row = self.conn.execute(
            f"""
            SELECT o.id, o.business_id, o.lead_id, o.to_phone, o.body, o.purpose, b.sms_number,
                   b.timezone, p.paused_until, p.state,
                   EXISTS (
                     SELECT 1 FROM events e
                     WHERE e.lead_id = o.lead_id
                       AND e.id > COALESCE(p.last_event_id, 0)
                       AND (e.event_type IN ('LEAD_REPLIED', 'JOB_COMPLETED')
                            OR starts_with(e.event_type, 'STATE_SET_'))
                   )
            FROM sms_outbox o
            JOIN businesses b ON b.id = o.business_id
            LEFT JOIN lead_projection p ON p.lead_id = o.lead_id
            WHERE o.id = (
              SELECT id FROM sms_outbox
              WHERE {where}
              ORDER BY created_at ASC
              LIMIT 1
              FOR UPDATE SKIP LOCKED
            )
            """,
            params,
        ).fetchone()
        if not row:
            self.conn.commit()
            return None
        outbox_id, business_id, lead_id, to_phone, body, purpose, from_phone, tz, paused_until, state, unseen = row

        if has_opted_out(self.conn, business_id, to_phone):
            return self._cancel(outbox_id, "recipient replied STOP")

        # A retry can come hours after the text was queued, so check again that it may still go.
        is_followup = purpose.startswith("FOLLOWUP_")
        if is_followup and state in ("COMPLETED", "DONE"):
            return self._cancel(outbox_id, "job completed")
        if is_followup or purpose == "REVIEW":
            now = datetime.now(timezone.utc)
            hold_until = within_business_hours(now, tz).next_send_at_utc
            if is_followup and paused_until and now < paused_until:
                hold_until = paused_until
            if is_followup and unseen:
                # A reply or completed job is not in the projection yet, so wait for it to get there.
                hold_until = now + timedelta(minutes=1)
            if hold_until:
                self.conn.execute("UPDATE sms_outbox SET next_attempt_at=%s WHERE id=%s", (hold_until, outbox_id))
                self.conn.commit()
                return "HELD"

        # Only the provider call belongs in this try: a database error is not a failed text.
        try:
            res = self.provider.send_sms(to_phone=to_phone, from_phone=from_phone, body=body)
        except Exception as e:
            self._record_failure(outbox_id, business_id, lead_id, to_phone, purpose, str(e))
            return "FAILED"

        try:
            self._mark_sent(outbox_id, res.provider_msg_id)
            if lead_id:
                event_prefix = _PURPOSE_TO_EVENT_TYPE.get(purpose, purpose)
                EventStore(self.conn).append_event(
                    business_id=business_id,
                    lead_id=lead_id,
                    event_type=f"{event_prefix}_SENT",
                    idempotency_key=f"sms_sent:{outbox_id}",
                    payload={"purpose": purpose, "to": to_phone, "provider_msg_id": res.provider_msg_id},
                )
            self.conn.commit()
        except Exception:
            # The text is out. Save at least that, so it is not sent again, then report the error.
            self.conn.rollback()
            self._mark_sent(outbox_id, res.provider_msg_id)
            self.conn.commit()
            raise
        return "SENT"

    def _cancel(self, outbox_id: UUID, reason: str) -> str:
        self.conn.execute(
            "UPDATE sms_outbox SET status='CANCELLED', last_error=%s WHERE id=%s", (reason, outbox_id)
        )
        self.conn.commit()
        return "CANCELLED"

    def _mark_sent(self, outbox_id: UUID, provider_msg_id: str) -> None:
        self.conn.execute(
            """
            UPDATE sms_outbox
            SET status='SENT', provider_msg_id=%s, sent_at=now(), last_error=NULL, attempts=attempts + 1
            WHERE id=%s
            """,
            (provider_msg_id, outbox_id),
        )

    def _record_failure(self, outbox_id, business_id, lead_id, to_phone, purpose, error: str) -> None:
        self.conn.execute(
            """
            UPDATE sms_outbox
            SET status='FAILED', last_error=%s, attempts=attempts + 1,
                next_attempt_at=now() + interval '1 minute' * power(4, LEAST(attempts, 3))
            WHERE id=%s
            """,
            (error, outbox_id),
        )
        if lead_id:
            EventStore(self.conn).append_event(
                business_id=business_id,
                lead_id=lead_id,
                event_type="SMS_FAILED",
                idempotency_key=f"sms_failed:{outbox_id}",
                payload={"purpose": purpose, "to": to_phone, "error": error},
            )
        self.conn.commit()
