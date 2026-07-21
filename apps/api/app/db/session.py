from __future__ import annotations

from contextlib import contextmanager
from psycopg_pool import ConnectionPool

from app.settings import settings

# Pool is initialized at app startup via init_pool() called from FastAPI lifespan.
# It is None until then — any request that arrives before startup completes
# will raise a clear AttributeError rather than a silent hang.
_pool: ConnectionPool | None = None


def init_pool() -> None:
    """Create the connection pool.  Call once from the FastAPI lifespan."""
    global _pool
    _pool = ConnectionPool(
        conninfo=settings.database_url,
        min_size=2,
        max_size=10,
        # Block callers for at most 30 s while waiting for a free connection.
        timeout=30,
        # psycopg3 keyword args forwarded to every connection open call.
        kwargs={"autocommit": False, "connect_timeout": 10},
    )


def close_pool() -> None:
    """Close the pool gracefully.  Call from the FastAPI lifespan shutdown."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def get_conn():
    """Borrow a connection from the pool.

    Usage is identical to the old bare-connection version so all routes work
    unchanged:

        with get_conn() as conn:
            with conn.cursor() as cur:
                ...
            conn.commit()
    """
    assert _pool is not None, "Connection pool has not been initialised — check app lifespan."
    with _pool.connection() as conn:
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
