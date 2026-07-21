from __future__ import annotations

from redis import Redis
from rq import Queue

from app.settings import settings


def main() -> None:
    redis_conn = Redis.from_url(settings.redis_url)
    q = Queue("default", connection=redis_conn)

    # Kickstart once; the heartbeat reschedules itself forever.
    q.enqueue("apps.worker.jobs.ops_heartbeat_job", 15, job_timeout=120)

    print("Kickstarted ops heartbeat (every 15s).")


if __name__ == "__main__":
    main()
