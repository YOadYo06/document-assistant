# Architecture

## Context
Users ask questions about their own PDFs. Answers must cite a document and page, never use another
user's data, and never use a deleted document.

| Target | Value |
|---|---|
| First token | p95 < 3 s |
| Full answer | p95 < 10 s |
| Ingest a 30-page PDF | < 60 s |
| Availability | 99.5 % (a goal; one Compose machine does not guarantee it) |

## Diagram
```mermaid
flowchart LR
  U[Angular] --> A[FastAPI]
  A --> R[(Redis: rate limits)]
  A --> S[(S3: PDF files)]
  A --> P[(PostgreSQL + pgvector)]
  A -- outbox --> P
  W[Worker] -- relay --> K{{Kafka}}
  K --> W
  W --> S
  W --> P
  A --> M[Embedding and reranker models]
  W --> M
  A --> L[LLM server]
```

Question path: embed → vector search + keyword search (owner filter in SQL) → rank fusion → rerank →
prompt → stream (SSE) → save answer and citations.

## Data model
`backend/app/migrations`.

## API
Interactive: `http://localhost:8000/docs`. Stored copy: `docs/openapi.json`.

## Decisions
`docs/adr`.

## Runbook
| Failure | How you notice | What happens / what to do |
|---|---|---|
| LLM down or slow | `llm_errors_total` rises | The user gets the retrieved passages and a notice. Restart the LLM server. |
| Worker crashes | Documents stay `PROCESSING` | Offset not committed: Kafka redelivers after restart. After 3 attempts the file is `FAILED`. |
| Kafka down | Rows pile up in `outbox` | Uploads still succeed and are sent when Kafka returns. |
| Corrupt PDF | `documents_failed_total` | `FAILED` at once, event on `document.failed`. Ask the user for another file. |
| Temporary error (S3, database, model) | "will retry offset" in worker log | Retried; `FAILED` and dead-lettered on the third attempt. |
| Redis down | "rate limit skipped" in log | Requests pass without rate limiting. Restart Redis. |
| Duplicate upload | HTTP 409 | Detected by SHA-256 per user. |
| Delete during ingestion | none | The worker locks the row before writing; a deleted row means nothing is written. |

To re-queue a failed document: set `status='UPLOADED', attempts=0` and insert a `document.uploaded` row in `outbox`.

## Evaluation results
Fill in from `python -m eval.run_eval --answers` with `MODELS=hf`.

| Settings | recall@5 | MRR | citation accuracy | not-found accuracy | first token p95 | full p95 |
|---|---|---|---|---|---|---|
| vector | | | | | | |
| hybrid | | | | | | |
| hybrid + rerank | | | | | | |

## Known limits
- Follow-up questions are answered without the earlier turns ("and for managers?" will not work).
- Deleting a document removes its chunks and citations, but old answers still contain the text they quoted.
- If the browser disconnects during an answer, that answer is not saved.
- No refresh tokens or password reset.
- Citations show which source the model named; nothing proves the sentence is supported (faithfulness is checked by hand).
- Long table layouts and mixed Arabic/Latin lines can extract badly: test with your own files.