from functools import lru_cache
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

MIGRATIONS = Path(__file__).parent / "migrations"


def migrate() -> None:
    """Runs each .sql file once, in name order. The lock stops two processes migrating together."""
    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(42)")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
        done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if file.name in done:
                continue
            with conn.transaction():
                conn.execute(file.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file.name,))


@lru_cache
def pool() -> ConnectionPool:
    """One shared pool. `with pool().connection()` commits on success and rolls back on error."""
    return ConnectionPool(
        settings.database_url, min_size=1, max_size=10, open=True, configure=register_vector,
        kwargs={"row_factory": dict_row}
    )