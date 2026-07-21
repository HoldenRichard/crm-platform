from __future__ import annotations

from redis import Redis
from rq import Worker, Queue

from app.settings import settings

LISTEN = ["default"]


def main():
    redis_conn = Redis.from_url(settings.redis_url)

    # RQ version-proof: do not rely on rq.Connection context manager
    queues = [Queue(name, connection=redis_conn) for name in LISTEN]
    worker = Worker(queues, connection=redis_conn)

    # If your RQ version doesn't support with_scheduler, set it False.
    worker.work(with_scheduler=True)


if __name__ == "__main__":
    main()
