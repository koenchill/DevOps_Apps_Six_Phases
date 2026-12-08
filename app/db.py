"""PostgreSQL operations with lazy connection pooling.

The Linux-only phase does not require psycopg or psycopg_pool to be installed.
"""
from contextlib import contextmanager
import os
from pathlib import Path
from threading import Lock

_POOL = None
_POOL_DSN = None
_POOL_LOCK = Lock()


def get_database_url():
    """Return DATABASE_URL from the environment or a mounted secret file."""
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    url_file = os.getenv("DATABASE_URL_FILE", "").strip()
    if url_file:
        return Path(url_file).read_text(encoding="utf-8").strip()
    return ""


def _connection_kwargs():
    connect_timeout = max(1, int(os.getenv("DB_CONNECT_TIMEOUT", "3")))
    statement_timeout_ms = max(500, int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "5000")))
    return {
        "connect_timeout": connect_timeout,
        "options": f"-c statement_timeout={statement_timeout_ms}",
    }


def _get_pool(dsn):
    global _POOL, _POOL_DSN
    try:
        from psycopg_pool import ConnectionPool
    except ImportError:
        return None

    with _POOL_LOCK:
        if _POOL is not None and _POOL_DSN == dsn:
            return _POOL
        if _POOL is not None:
            _POOL.close()
            _POOL = None
            _POOL_DSN = None

        min_size = max(1, int(os.getenv("DB_POOL_MIN_SIZE", "1")))
        max_size = max(min_size, int(os.getenv("DB_POOL_MAX_SIZE", "10")))
        pool_timeout = max(1.0, float(os.getenv("DB_POOL_TIMEOUT", "5")))
        _POOL = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=pool_timeout,
            kwargs=_connection_kwargs(),
            open=True,
        )
        _POOL_DSN = dsn
        return _POOL


def close_pool():
    """Close the active database connection pool during graceful shutdown."""
    global _POOL, _POOL_DSN
    with _POOL_LOCK:
        if _POOL is not None:
            _POOL.close()
            _POOL = None
            _POOL_DSN = None


@contextmanager
def connect():
    """Yield a PostgreSQL connection from the pool, or fall back to direct connect."""
    dsn = get_database_url()
    if not dsn:
        raise RuntimeError("DATABASE_URL is not configured")

    pool = _get_pool(dsn)
    if pool is not None:
        with pool.connection() as connection:
            yield connection
        return

    import psycopg

    with psycopg.connect(dsn, **_connection_kwargs()) as connection:
        yield connection


def migrate():
    """Create schema objects and indexes idempotently under an advisory lock."""
    with connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(160001)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS service_checks (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                service TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('up', 'down')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_service_checks_created_at
            ON service_checks (created_at DESC)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_service_checks_service_id
            ON service_checks (service, id DESC)
        """)


def check():
    """Verify database connectivity and table availability."""
    with connect() as connection:
        connection.execute("SELECT 1 FROM service_checks LIMIT 1")


def add(service, status):
    """Insert a service check record and return its representation."""
    with connect() as connection:
        row = connection.execute(
            "INSERT INTO service_checks (service, status) VALUES (%s, %s) "
            "RETURNING id, created_at",
            (service, status),
        ).fetchone()
        record = {"id": row[0], "service": service, "status": status}
        if len(row) > 1 and row[1] is not None:
            record["created_at"] = row[1].isoformat()
        return record


def recent(limit=50, service=None):
    """Return recent service check records, optionally filtered by service."""
    bounded_limit = max(1, min(int(limit), 200))
    with connect() as connection:
        if service:
            rows = connection.execute(
                "SELECT id, service, status, created_at FROM service_checks "
                "WHERE service = %s ORDER BY id DESC LIMIT %s",
                (service, bounded_limit),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT id, service, status, created_at FROM service_checks "
                "ORDER BY id DESC LIMIT %s",
                (bounded_limit,),
            ).fetchall()
        result = []
        for row in rows:
            item = {"id": row[0], "service": row[1], "status": row[2]}
            if len(row) > 3 and row[3] is not None:
                item["created_at"] = row[3].isoformat()
            result.append(item)
        return result


if __name__ == "__main__":
    try:
        migrate()
    finally:
        close_pool()
