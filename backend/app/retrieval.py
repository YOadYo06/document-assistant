"""Step 1 of retrieval: vector search only. It is the baseline we measure before improving."""
from dataclasses import dataclass
from uuid import UUID

from app.config import settings
from app.db import pool
from app.models import models
from app.text import search_form


@dataclass
class Passage:
    chunk_id: int
    document_id: UUID
    filename: str
    page: int
    text: str
    score: float = 0.0


def retrieve(owner: UUID, question: str, top_k: int | None = None) -> list[Passage]:
    vector = models().embed([search_form(question)])[0]
    with pool().connection() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.document_id, d.filename, c.page, c.text, 1 - (c.embedding <=> %s) AS score
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE d.owner_id = %s AND d.status = 'READY'   -- isolation is part of the query itself
            ORDER BY c.embedding <=> %s                    -- <=> is cosine distance
            LIMIT %s
            """,
            (vector, owner, vector, top_k or settings.top_k),
        ).fetchall()
    return [Passage(r["id"], r["document_id"], r["filename"], r["page"], r["text"], r["score"]) for r in rows]