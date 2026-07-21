from __future__ import annotations

from redis import Redis
from rq import Queue

from app.settings import settings


def main() -> None:
    r = Redis.from_url(settings.redis_url)
    q = Queue("default", connection=r)

    failed = q.failed_job_registry.count
    started = q.started_job_registry.count
    deferred = q.deferred_job_registry.count
    scheduled = q.scheduled_job_registry.count

    print("Before cleanup:")
    print(" queued:", q.count)
    print(" failed:", failed)
    print(" started:", started)
    print(" deferred:", deferred)
    print(" scheduled:", scheduled)

    # Clear registries (does not delete successful history; just removes stale registry entries)
    q.failed_job_registry.clear()
    q.started_job_registry.cleanup()
    q.deferred_job_registry.cleanup()
    q.scheduled_job_registry.cleanup()

    print("\nAfter cleanup:")
    print(" queued:", q.count)
    print(" failed:", q.failed_job_registry.count)


if __name__ == "__main__":
    main()
