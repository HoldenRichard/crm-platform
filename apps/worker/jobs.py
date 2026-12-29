from __future__ import annotations

from datetime import datetime, timezone, timedelta
from uuid import UUID

import psycopg
from redis import Redis
from rq import Queue
from rq.job import Job

from app.settings import settings
from app.services.task_enforcer import TaskEnforcer
from app.services.event_processor import EventProcessor
from app.services.enforcement_engine import EnforcementEngine
from app.services.messaging import has_opted_out
from app.services.outbox_sender import OutboxSender


def process_lead_job(business_id: str, lead_id: str) -> None:
    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        enforcer = TaskEnforcer(conn)
        processor = EventProcessor(conn, enforcer)
        processor.process_lead(UUID(business_id), UUID(lead_id))
        conn.commit()
    finally:
        conn.close()


def enforcement_tick_job(limit: int = 200) -> int:
    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        now = datetime.now(timezone.utc)
        engine = EnforcementEngine(conn)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, business_id, lead_id, task_type
                FROM tasks
                WHERE status='OPEN' AND due_at <= %s
                ORDER BY due_at ASC
                LIMIT %s
                """,
                (now, limit),
            )
            rows = cur.fetchall()

        for task_id, business_id, lead_id, task_type in rows:
            tid = UUID(str(task_id))
            bid = UUID(str(business_id))
            lid = UUID(str(lead_id))

            if task_type == "ACK_DUE":
                engine.queue_ack_if_due(bid, lid, now, task_id=tid)
            elif task_type == "FOLLOWUP_1_DUE":
                engine.queue_followup_if_due(bid, lid, now, followup_n=1, task_id=tid)
            elif task_type == "FOLLOWUP_2_DUE":
                engine.queue_followup_if_due(bid, lid, now, followup_n=2, task_id=tid)
            elif task_type == "FOLLOWUP_3_DUE":
                engine.queue_followup_if_due(bid, lid, now, followup_n=3, task_id=tid)
            elif task_type == "REVIEW_DUE":
                engine.queue_review_if_due(bid, lid, now, task_id=tid)

        conn.commit()
        return len(rows)
    finally:
        conn.close()


def send_sms_outbox_job(limit: int = 50) -> int:
    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        sender = OutboxSender(conn)
        n = sender.send_batch(limit=limit)
        conn.commit()
        return n
    finally:
        conn.close()


def _lead_is_unsubscribed(conn: psycopg.Connection, lead_id: UUID) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT business_id, primary_phone FROM leads WHERE id=%s", (lead_id,))
        business_id, phone = cur.fetchone()
    return has_opted_out(conn, business_id, phone)


def scan_overdue_tasks_job() -> list[dict]:
    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        now = datetime.now(timezone.utc)
        enforcer = TaskEnforcer(conn)
        engine = EnforcementEngine(conn)

        # 1) OPEN -> OVERDUE (sets overdue_at)
        newly_overdue = enforcer.scan_and_mark_overdue(now)

        # 2) L1 immediately for newly overdue (unless unsubscribed)
        for item in newly_overdue:
            task_id = UUID(item["task_id"])
            lead_id = UUID(item["lead_id"])

            if _lead_is_unsubscribed(conn, lead_id):
                continue

            did_mark = enforcer.mark_task_escalation_alerted(task_id, level=1, now=now)
            if not did_mark:
                continue

            engine.alert_owner_escalation(
                business_id=UUID(item["business_id"]),
                lead_id=lead_id,
                task_id=item["task_id"],
                task_type=item["task_type"],
                level=1,
            )

        # 3) L2/L3 escalation for still overdue tasks.
        #    Advance only ONE level per run to avoid bursts.
        candidates = enforcer.get_overdue_tasks_candidate_for_escalation(now, limit=500)

        for t in candidates:
            task_id = UUID(t["task_id"])
            business_id = UUID(t["business_id"])
            lead_id = UUID(t["lead_id"])
            task_type = t["task_type"]

            if _lead_is_unsubscribed(conn, lead_id):
                continue

            overdue_at_raw = t.get("overdue_at")
            if not overdue_at_raw:
                continue

            overdue_at = datetime.fromisoformat(overdue_at_raw)
            eligible_level = enforcer.compute_eligible_escalation_level(overdue_at, now)

            alerted_level = int(t.get("alerted_level") or 0)
            next_level = alerted_level + 1

            if next_level > 3:
                continue
            if next_level > eligible_level:
                continue

            engine.alert_owner_escalation(
                business_id=business_id,
                lead_id=lead_id,
                task_id=t["task_id"],
                task_type=task_type,
                level=next_level,
            )

            enforcer.mark_task_escalation_alerted(task_id, level=next_level, now=now)

        conn.commit()
        return newly_overdue
    finally:
        conn.close()


def process_pending_leads_job(limit: int = 200) -> int:
    """
    Process every lead with events its projection has not seen, such as the *_SENT
    events the sender writes. Also picks up a lead whose queued job was lost.
    """
    conn = psycopg.connect(settings.database_url, autocommit=True)
    try:
        rows = conn.execute(
            """
            SELECT l.business_id, l.id
            FROM leads l
            LEFT JOIN lead_projection p ON p.lead_id = l.id
            WHERE EXISTS (
              SELECT 1 FROM events e
              WHERE e.lead_id = l.id AND e.id > COALESCE(p.last_event_id, 0)
            )
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
    finally:
        conn.close()

    errors = []
    for business_id, lead_id in rows:
        try:
            process_lead_job(str(business_id), str(lead_id))
        except Exception as exc:  # one bad lead must not hold up the others
            errors.append((str(lead_id), str(exc)))
    if errors:
        raise RuntimeError(f"could not process leads: {errors}")
    return len(rows)


HEARTBEAT = "apps.worker.jobs.ops_heartbeat_job"


def ops_heartbeat_job(interval_seconds: int = 15) -> None:
    """
    Self-rescheduling enforcement clock.
    Avoids rq-scheduler API/version mismatch entirely.
    """
    redis_conn = Redis.from_url(settings.redis_url)
    q = Queue("default", connection=redis_conn)

    # Schedule the next beat before doing any work, so a crash cannot stop the clock.
    # Skip it if one is already waiting, so starting the clock twice never doubles it.
    waiting = Job.fetch_many(q.scheduled_job_registry.get_job_ids(), connection=redis_conn)
    if not any(job and job.func_name == HEARTBEAT for job in waiting):
        q.enqueue_in(timedelta(seconds=interval_seconds), HEARTBEAT, interval_seconds, job_timeout=120)

    errors = []
    # Order matters: send, let the sent texts close their tasks, and only then look for overdue ones.
    for job_fn in (
        enforcement_tick_job,
        send_sms_outbox_job,
        process_pending_leads_job,
        scan_overdue_tasks_job,
    ):
        try:
            job_fn()
        except Exception as exc:
            # Log and continue — one failing sub-job must not stall the others
            import traceback
            print(f"[ops_heartbeat] {job_fn.__name__} failed: {exc}\n{traceback.format_exc()}")
            errors.append((job_fn.__name__, str(exc)))

    if errors:
        raise RuntimeError(f"ops_heartbeat sub-job errors: {errors}")
