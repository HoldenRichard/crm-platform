from __future__ import annotations

from redis import Redis
from rq import Queue

from app.settings import settings


def enqueue_process_lead(business_id: str, lead_id: str) -> None:
    redis_conn = Redis.from_url(settings.redis_url)
    q = Queue("default", connection=redis_conn)
    q.enqueue("apps.worker.jobs.process_lead_job", business_id, lead_id, job_timeout=60)
