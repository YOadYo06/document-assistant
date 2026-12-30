"""Transactional outbox. Postgres and Kafka are two systems: a crash between "save" and "publish"
would lose the event. So the event is saved with the data, and sent afterwards."""
from confluent_kafka import Producer
from psycopg.types.json import Jsonb

from app.db import pool

UPLOADED = "document.uploaded"
DELETED = "document.deleted"
DEAD = "document.failed"  # the dead-letter topic: a human looks at these


def add(conn, topic: str, key, payload: dict) -> None:
    conn.execute("INSERT INTO outbox (topic, msg_key, payload) VALUES (%s, %s, %s)",
                 (topic, str(key), Jsonb(payload)))


def relay_once(producer: Producer) -> int:
    """Sends waiting events. A row is deleted only after Kafka confirms it ("at least once")."""
    with pool().connection() as conn:
        rows = conn.execute(
            "SELECT id, topic, msg_key, payload::text AS payload FROM outbox "
            "ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED"  # two workers never take the same row
        ).fetchall()
        delivered: list[int] = []
        for row in rows:
            producer.produce(
                row["topic"], key=row["msg_key"], value=row["payload"],
                on_delivery=lambda error, _, row_id=row["id"]: None if error else delivered.append(row_id),
            )
        producer.flush(10)
        if delivered:
            conn.execute("DELETE FROM outbox WHERE id = ANY(%s)", (delivered,))
    return len(delivered)