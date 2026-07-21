from __future__ import annotations

import os
from pathlib import Path

import psycopg
from app.settings import settings


MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "apps" / "api" / "app" / "db" / "migrations"


def ensure_migrations_table(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              filename TEXT PRIMARY KEY,
              applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
    conn.commit()


def already_applied(conn: psycopg.Connection) -> set[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT filename FROM schema_migrations")
        return {r[0] for r in cur.fetchall()}


def apply_one(conn: psycopg.Connection, filename: str, sql: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql)
        cur.execute(
            "INSERT INTO schema_migrations (filename) VALUES (%s) ON CONFLICT (filename) DO NOTHING",
            (filename,),
        )
    conn.commit()


def main() -> None:
    if not MIGRATIONS_DIR.exists():
        raise SystemExit(f"migrations dir not found: {MIGRATIONS_DIR}")

    conn = psycopg.connect(settings.database_url, autocommit=False)
    try:
        ensure_migrations_table(conn)
        applied = already_applied(conn)

        files = sorted([p for p in MIGRATIONS_DIR.iterdir() if p.suffix == ".sql"])
        for path in files:
            fname = path.name
            if fname in applied:
                continue

            sql = path.read_text(encoding="utf-8")
            apply_one(conn, fname, sql)
            print(f"Applied migration {fname}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
