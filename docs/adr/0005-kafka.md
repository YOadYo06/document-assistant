# ADR 0005: asynchronous ingestion with Kafka and an outbox

**Status:** accepted

**Decision:** The API stores the file and an event; a worker ingests.

**Alternatives:** Process inside the request.

**Reason:** Retries and no request timeouts; the outbox means no lost events.

**Cost we accept:** More moving parts. Corrupt files are not retried, unlike temporary errors.