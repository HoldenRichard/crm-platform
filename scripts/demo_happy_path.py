from __future__ import annotations

import sys
from datetime import datetime, timezone
from uuid import UUID

import psycopg

from app.settings import settings
from app.services.event_store import EventStore
from app.services.lead_ingest import LeadIngestService

# We call the same job functions you already use, but synchronously for determinism.
from apps.worker import jobs


TEST_BUSINESS_ID = UUID("11111111-1111-1111-1111-111111111111")
TEST_BUSINESS_NAME = "Test Plumbing"
TEST_OWNER_PHONE = "+15550001111"
TEST_SMS_NUMBER = "+15559990000"
TEST_TIMEZONE = "America/New_York"


def ensure_test_business(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO businesses (id, name, owner_phone, timezone, sms_number)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (TEST_BUSINESS_ID, TEST_BUSINESS_NAME, TEST_OWNER_PHONE, TEST_TIMEZONE, TEST_SMS_NUMBER),
        )
    conn.commit()


def create_lead_and_ingest_event(conn: psycopg.Connection) -> UUID:
    """
    Creates (or reuses) a lead and appends LEAD_INGESTED with a unique idempotency key.
    """
    now = datetime.now(timezone.utc)
    unique = now.strftime("%Y%m%d-%H%M%S")

    # Pick a non-unsubscribed test phone number. Keep consistent per run for easier tracing.
    lead_phone = "+15550007777"

    ingest = LeadIngestService(conn)
    lead_id = ingest.get_or_create_lead(
        business_id=TEST_BUSINESS_ID,
        phone=lead_phone,
        name="Demo Lead",
        source="web_form",
        now=now,
    )

    store = EventStore(conn)
    store.append_event(
        business_id=TEST_BUSINESS_ID,
        lead_id=lead_id,
        event_type="LEAD_INGESTED",
        idempotency_key=f"demo:webform:{unique}",
        payload={"source": "web_form", "demo": True},
    )
    conn.commit()
    return lead_id


def mark_job_completed(conn: psycopg.Connection, lead_id: UUID) -> None:
    store = EventStore(conn)
    store.append_event(
        business_id=TEST_BUSINESS_ID,
        lead_id=lead_id,
        event_type="JOB_COMPLETED",
        idempotency_key=f"demo:job_completed:{lead_id}",
        payload={"demo": True},
    )
    conn.commit()


def print_lead_status(conn: psycopg.Connection, lead_id: UUID) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, event_type FROM events WHERE lead_id=%s ORDER BY id",
            (lead_id,),
        )
        events = cur.fetchall()

        cur.execute(
            """
            SELECT task_type, status, due_at
            FROM tasks
            WHERE lead_id=%s
            ORDER BY created_at
            """,
            (lead_id,),
        )
        tasks = cur.fetchall()

        cur.execute(
            """
            SELECT purpose, status, last_error
            FROM sms_outbox
            WHERE lead_id=%s
            ORDER BY created_at
            """,
            (lead_id,),
        )
        outbox = cur.fetchall()

    print("\n=== DEMO RESULT ===")
    print("lead_id:", str(lead_id))
    print("\nEvents:")
    for e in events:
        print(" ", e)

    print("\nTasks:")
    for t in tasks:
        print(" ", t)

    print("\nOutbox:")
    for o in outbox:
        print(" ", o)
    print("=== END ===\n")


def assert_expected(events: list[tuple[int, str]]) -> None:
    types = [t for (_, t) in events]
    required = ["LEAD_INGESTED", "ACK_QUEUED", "ACK_SENT", "JOB_COMPLETED", "REVIEW_QUEUED", "REVIEW_SENT"]
    missing = [r for r in required if r not in types]
    if missing:
        raise SystemExit(f"DEMO FAILED: missing events: {missing}")


def main() -> None:
    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        ensure_test_business(conn)

        lead_id = create_lead_and_ingest_event(conn)

        # Phase 1: process lead -> create ACK task; tick -> queue ACK; send -> ACK_SENT
        jobs.process_lead_job(str(TEST_BUSINESS_ID), str(lead_id))
        jobs.enforcement_tick_job()
        jobs.send_sms_outbox_job()

        # Phase 2: mark job completed -> REVIEW_DUE task -> tick -> REVIEW_QUEUED -> send -> REVIEW_SENT
        conn2 = psycopg.connect(settings.database_url, autocommit=False)
        try:
            mark_job_completed(conn2, lead_id)
        finally:
            conn2.close()

        jobs.process_lead_job(str(TEST_BUSINESS_ID), str(lead_id))
        jobs.enforcement_tick_job()
        jobs.send_sms_outbox_job()

        # Verify + print
        conn3 = psycopg.connect(settings.database_url, autocommit=False)
        try:
            with conn3.cursor() as cur:
                cur.execute(
                    "SELECT id, event_type FROM events WHERE lead_id=%s ORDER BY id",
                    (lead_id,),
                )
                events = cur.fetchall()
            assert_expected(events)
            print_lead_status(conn3, lead_id)
        finally:
            conn3.close()

        print("DEMO OK")
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print("DEMO FAILED:", repr(e), file=sys.stderr)
        raise
