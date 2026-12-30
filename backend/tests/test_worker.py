import pytest
from confluent_kafka import Producer

from app import events, ingestion, worker
from app.config import settings
from app.db import pool
from tests.pdfs import make_pdf, upload


@pytest.fixture
def kafka(monkeypatch):
    """A small Kafka cluster built into the client library: real protocol, no Docker."""
    cluster = Producer({"test.mock.num.brokers": 1})
    broker = next(iter(cluster.list_topics(timeout=5).brokers.values()))
    monkeypatch.setattr(settings, "kafka_servers", f"{broker.host}:{broker.port}")
    with pool().connection() as conn:
        conn.execute("DELETE FROM outbox")
    yield cluster


def status(client, headers, doc_id):
    return client.get(f"/v1/documents/{doc_id}", headers=headers).json()["status"]


def test_upload_goes_through_outbox_and_kafka(client, new_user, kafka):
    alice = new_user()
    doc_id = upload(client, alice, make_pdf("Delivered through Kafka.")).json()["id"]
    assert status(client, alice, doc_id) == "UPLOADED"  # nothing happens without the worker

    assert events.relay_once(Producer({"bootstrap.servers": settings.kafka_servers})) == 1
    consumer = worker.new_consumer()
    try:
        assert any(worker.consume_one(consumer) for _ in range(30))
    finally:
        consumer.close()
    assert status(client, alice, doc_id) == "READY"


def test_temporary_errors_are_retried_then_dead_lettered(client, new_user, kafka, monkeypatch):
    alice = new_user()
    doc_id = upload(client, alice, make_pdf("Never processed.")).json()["id"]

    def boom(_):
        raise ConnectionError("S3 is down")

    monkeypatch.setattr(ingestion, "process", boom)
    for _ in range(settings.max_attempts - 1):
        with pytest.raises(ConnectionError):
            worker.handle(events.UPLOADED, {"document_id": doc_id})
    worker.handle(events.UPLOADED, {"document_id": doc_id})  # last attempt: no exception
    assert status(client, alice, doc_id) == "FAILED"
    with pool().connection() as conn:
        topics = [r["topic"] for r in conn.execute("SELECT topic FROM outbox WHERE msg_key = %s", (doc_id,))]
    assert events.DEAD in topics


def test_document_deleted_before_processing_is_ignored(client, new_user, kafka):
    alice = new_user()
    doc_id = upload(client, alice, make_pdf("Short lived.")).json()["id"]
    client.delete(f"/v1/documents/{doc_id}", headers=alice)
    worker.handle(events.UPLOADED, {"document_id": doc_id})  # must not fail or recreate anything