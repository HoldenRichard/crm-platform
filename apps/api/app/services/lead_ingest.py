from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import psycopg


DEDUP_WINDOW = timedelta(days=7)


class LeadIngestService:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def get_or_create_lead(
        self,
        business_id: UUID,
        phone: str,
        name: str | None,
        source: str,
        now: datetime,
    ) -> UUID:
        now = now.astimezone(timezone.utc)
        window_start = now - DEDUP_WINDOW

        # Prefer reusing an "open" lead:
        # - created in last 7 days
        # - not in DONE state (or no projection yet)
        with self.conn.cursor() as cur:
            cur.execute(
                """
                SELECT l.id
                FROM leads l
                LEFT JOIN lead_projection p ON p.lead_id = l.id
                WHERE l.business_id = %s
                  AND l.primary_phone = %s
                  AND l.created_at >= %s
                  AND (p.state IS NULL OR p.state <> 'DONE')
                ORDER BY l.created_at DESC
                LIMIT 1
                """,
                (business_id, phone, window_start),
            )
            row = cur.fetchone()
            if row:
                return UUID(str(row[0]))

        # Otherwise create a new lead
        lead_id = uuid4()
        with self.conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO leads (id, business_id, primary_phone, name, source)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (lead_id, business_id, phone, name, source),
            )
        return lead_id
