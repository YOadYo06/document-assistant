"""Separate process:  python -m app.worker
Sends outbox events to Kafka, and ingests uploaded documents."""
import json
import logging
import threading
import time
from uuid import UUID

from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from prometheus_client import start_http_server

from app import events, ingestion, storage
from app.config import settings
from app.db import migrate, pool
from app.parsing import UnreadableDocument

log = logging.getLogger("worker")


def give_up(doc_id: UUID, reason: str) -> None:
    ingestion.mark_failed(doc_id, reason)
    with pool().connection() as conn:
        events.add(conn, events.DEAD, doc_id, {"document_id": str(doc_id), "reason": reason[:500]})


def handle(topic: str, payload: dict) -> None:
    """Returning means "done, commit the offset". Raising means "deliver it again"."""
    if topic == events.DELETED:
        storage.delete(payload["s3_key"])  # deleting twice is harmless
        return
    doc_id = UUID(payload["document_id"])
    with pool().connection() as conn:
        # Counted BEFORE the work, so a file that crashes the whole process is also counted
        row = conn.execute(
            "UPDATE documents SET attempts = attempts + 1 WHERE id = %s AND status IN ('UPLOADED', 'PROCESSING') "
            "RETURNING attempts", (doc_id,)
        ).fetchone()
    if not row:
        return  # deleted, or already finished
    if row["attempts"] > settings.max_attempts:
        give_up(doc_id, "the worker stopped several times while processing this file")
        return
    try:
        ingestion.process(doc_id)
    except UnreadableDocument as error:
        give_up(doc_id, str(error))  # the same file will fail the same way: no retry
    except Exception as error:
        if row["attempts"] >= settings.max_attempts:
            give_up(doc_id, str(error))
        else:
            raise


def consume_one(consumer: Consumer, timeout: float = 1.0) -> bool:
    message = consumer.poll(timeout)
    if message is None:
        return False
    if message.error():
        log.warning("kafka: %s", message.error())
        return False
    try:
        handle(message.topic(), json.loads(message.value()))
    except Exception:
        log.exception("will retry offset %s", message.offset())
        consumer.seek(TopicPartition(message.topic(), message.partition(), message.offset()))
        time.sleep(2)
        return False
    consumer.commit(message, asynchronous=False)  # only after the work is done
    return True


def new_consumer() -> Consumer:
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_servers,
        "group.id": "ingestion",
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
        "max.poll.interval.ms": 900_000,  # a large scanned PDF can take minutes
    })
    consumer.subscribe([events.UPLOADED, events.DELETED])
    return consumer


def create_topics() -> None:
    admin = AdminClient({"bootstrap.servers": settings.kafka_servers})
    topics = [NewTopic(name, num_partitions=3, replication_factor=1)
              for name in (events.UPLOADED, events.DELETED, events.DEAD)]
    for name, result in admin.create_topics(topics).items():
        try:
            result.result(timeout=10)
        except (KafkaException, TimeoutError) as error:
            log.info("topic %s not created: %s", name, error)  # usually "already exists"


def relay_forever() -> None:
    producer = Producer({"bootstrap.servers": settings.kafka_servers, "message.timeout.ms": 8000})
    while True:
        try:
            sent = events.relay_once(producer)
        except Exception:
            log.exception("outbox relay failed")
            sent = 0
        if not sent:
            time.sleep(0.5)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    if not settings.kafka_servers:
        raise SystemExit("set KAFKA_SERVERS, for example KAFKA_SERVERS=localhost:9092")
    migrate()
    storage.create_bucket()
    create_topics()
    start_http_server(9100)  # http://localhost:9100/metrics
    threading.Thread(target=relay_forever, daemon=True).start()
    consumer = new_consumer()
    log.info("worker ready")
    try:
        while True:
            consume_one(consumer)
    finally:
        consumer.close()


if __name__ == "__main__":
    main()