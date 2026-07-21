"""
Seed script — populates one demo business + 10 leads across all states.

Usage:
  cd /path/to/sms-enforcer
  PYTHONPATH=apps/api python scripts/seed.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from uuid import uuid4

# Load .env
from dotenv import load_dotenv
load_dotenv()

import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]

BIZ_ID = uuid4()
BIZ_NAME = "Apex Plumbing LLC"
OWNER_PHONE = "+15550001000"
SMS_NUMBER = "+15550002000"
TIMEZONE = "America/New_York"

LEADS = [
    # (name_or_None, phone, source, state, hours_ago)
    ("James Carter",   "+15551001001", "missed_call",   "NEW",              1),
    ("Priya Sharma",   "+15551001002", "inbound_sms",   "NEW",              3),
    ("Mike Torres",    "+15551001003", "web_form",      "NEW",             12),
    ("Dana White",     "+15551001004", "missed_call",   "ACKED",            6),
    ("Lena Brooks",    "+15551001005", "answered_call", "ACKED",           18),
    ("Sam Okonkwo",    "+15551001006", "inbound_sms",   "FOLLOWUP_PENDING", 24),
    ("Tracy Nguyen",   "+15551001007", "missed_call",   "FOLLOWUP_PENDING", 48),
    ("Carlos Reyes",   "+15551001008", "web_form",      "COMPLETED",        72),
    (None,             "+15551001009", "inbound_sms",   "DONE",             96),
    ("Robin Walsh",    "+15551001010", "missed_call",   "DONE",            120),
]

STATE_TO_TRANSITIONS = {
    "NEW":              [],
    "ACKED":            ["ACKED"],
    "FOLLOWUP_PENDING": ["ACKED", "FOLLOWUP_PENDING"],
    "COMPLETED":        ["ACKED", "FOLLOWUP_PENDING", "COMPLETED"],
    "DONE":             ["ACKED", "FOLLOWUP_PENDING", "COMPLETED", "DONE"],
}


def now_minus(hours: float) -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=hours)


def main():
    conn = psycopg.connect(DATABASE_URL, autocommit=False)

    with conn:
        with conn.cursor() as cur:
            # ── Business ──────────────────────────────────────────────────────
            cur.execute(
                """
                INSERT INTO businesses (id, name, owner_phone, timezone, sms_number)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (BIZ_ID, BIZ_NAME, OWNER_PHONE, TIMEZONE, SMS_NUMBER),
            )
            print(f"✓ Business: {BIZ_NAME} ({BIZ_ID})")

            # ── Leads + projections ───────────────────────────────────────────
            for name, phone, source, target_state, hours_ago in LEADS:
                lead_id = uuid4()
                created_at = now_minus(hours_ago)

                cur.execute(
                    """
                    INSERT INTO leads (id, business_id, primary_phone, name, source, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (lead_id, BIZ_ID, phone, name, source, created_at),
                )

                acked_at = None
                completed_at = None
                last_touch = created_at

                transitions = STATE_TO_TRANSITIONS[target_state]
                for t in transitions:
                    last_touch = last_touch + timedelta(hours=1)
                    if t == "ACKED":
                        acked_at = last_touch
                    if t in ("COMPLETED", "DONE"):
                        completed_at = last_touch

                cur.execute(
                    """
                    INSERT INTO lead_projection
                        (lead_id, business_id, state, last_touch_at, acknowledged_at, completed_at, unsubscribed)
                    VALUES (%s, %s, %s, %s, %s, %s, false)
                    ON CONFLICT (lead_id) DO UPDATE SET
                        state = EXCLUDED.state,
                        last_touch_at = EXCLUDED.last_touch_at,
                        acknowledged_at = EXCLUDED.acknowledged_at,
                        completed_at = EXCLUDED.completed_at
                    """,
                    (lead_id, BIZ_ID, target_state, last_touch, acked_at, completed_at),
                )

                # Insert a dummy outbound SMS for non-NEW leads
                if target_state != "NEW":
                    cur.execute(
                        """
                        INSERT INTO sms_outbox
                            (id, business_id, lead_id, to_phone, body, purpose, idempotency_key, status, created_at, sent_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 'SENT', %s, %s)
                        """,
                        (
                            uuid4(), BIZ_ID, lead_id, phone,
                            "Hi, thanks for reaching out! We'll follow up shortly.",
                            "ACK_SENT",
                            f"seed-ack-{lead_id}",
                            now_minus(hours_ago - 1),
                            now_minus(hours_ago - 1),
                        ),
                    )

                display = name or phone
                print(f"  ✓ Lead: {display:<20} → {target_state}")

    conn.close()
    print(f"\nDone! Open http://localhost:3000/dashboard/{BIZ_ID}")


if __name__ == "__main__":
    main()
