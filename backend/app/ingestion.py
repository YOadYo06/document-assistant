"""Turns an uploaded PDF into searchable chunks. Safe to run twice for the same document."""
import logging
from collections import Counter
from uuid import UUID

from app import metrics, storage
from app.chunking import chunk_pages
from app.config import settings
from app.db import pool
from app.models import models
from app.parsing import UnreadableDocument, extract_pages
from app.text import detect_language, search_form

log = logging.getLogger(__name__)
TS_CONFIG = {"fr": "french", "en": "english", "ar": "arabic"}


@metrics.INGESTION.time()
def process(doc_id: UUID) -> None:
    """Raises on failure, so the caller decides whether to retry."""
    with pool().connection() as conn:
        doc = conn.execute(
            "UPDATE documents SET status = 'PROCESSING' WHERE id = %s AND status <> 'READY' RETURNING s3_key",
            (doc_id,),
        ).fetchone()
    if not doc:
        return  # deleted, or already done

    pages = extract_pages(storage.get(doc["s3_key"]))
    chunks = chunk_pages(pages, models().count_tokens, settings.chunk_tokens, settings.chunk_overlap)
    if not chunks:
        raise UnreadableDocument("no text found, even with OCR")
    vectors = models().embed([search_form(c.text) for c in chunks])
    languages = [detect_language(c.text) for c in chunks]

    with pool().connection() as conn:  # one transaction
        # Lock the row. If the user deleted the document meanwhile, write nothing.
        if not conn.execute("SELECT 1 FROM documents WHERE id = %s FOR UPDATE", (doc_id,)).fetchone():
            return
        conn.execute("DELETE FROM chunks WHERE document_id = %s", (doc_id,))
        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO chunks (document_id, page, position, text, ts_config, tsv, embedding)
                VALUES (%s, %s, %s, %s, %s::regconfig, to_tsvector(%s::regconfig, %s), %s)
                """,
                [
                    (doc_id, c.page, c.position, c.text, TS_CONFIG[lang], TS_CONFIG[lang], search_form(c.text), v)
                    for c, lang, v in zip(chunks, languages, vectors)
                ],
            )
        conn.execute(
            "UPDATE documents SET status = 'READY', lang = %s, error = NULL WHERE id = %s",
            (Counter(languages).most_common(1)[0][0], doc_id),
        )


def mark_failed(doc_id: UUID, reason: str) -> None:
    metrics.FAILED_DOCUMENTS.inc()
    with pool().connection() as conn:
        conn.execute("UPDATE documents SET status = 'FAILED', error = %s WHERE id = %s", (reason[:500], doc_id))


def process_in_background(doc_id: UUID) -> None:
    """Used while there is no queue (roadmap weeks 1 to 3)."""
    try:
        process(doc_id)
    except Exception as error:
        log.exception("ingestion failed for %s", doc_id)
        mark_failed(doc_id, str(error))