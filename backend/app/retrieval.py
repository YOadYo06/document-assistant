"""Hybrid retrieval: vector search (meaning) + full-text search (exact words), merged with RRF,
then a reranker reads question and passage together and decides the final order."""
from dataclasses import dataclass
from uuid import UUID

from app.config import settings
from app.db import pool
from app.fusion import rrf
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


# Both searches filter by owner and status inside SQL, never afterwards in Python
MINE = "FROM chunks c JOIN documents d ON d.id = c.document_id WHERE d.owner_id = %(owner)s AND d.status = 'READY'"

VECTOR_SQL = f"SELECT c.id {MINE} ORDER BY c.embedding <=> %(vector)s LIMIT %(limit)s"

# plainto_tsquery requires ALL words. A question rarely matches that way, so we switch to OR.
# Each chunk is searched with the dictionary of its own language.
KEYWORD_SQL = f"""
WITH q AS (
    SELECT config::regconfig AS config,
           replace(plainto_tsquery(config::regconfig, %(question)s)::text, '&', '|')::tsquery AS query
    FROM unnest(ARRAY['french', 'english', 'arabic']) AS config
)
SELECT c.id FROM chunks c
JOIN documents d ON d.id = c.document_id
JOIN q ON q.config = c.ts_config AND c.tsv @@ q.query
WHERE d.owner_id = %(owner)s AND d.status = 'READY'
ORDER BY ts_rank_cd(c.tsv, q.query) DESC, c.id
LIMIT %(limit)s
"""


def retrieve(owner: UUID, question: str, top_k: int | None = None) -> list[Passage]:
    text = search_form(question)
    params = {"owner": owner, "question": text, "vector": models().embed([text])[0], "limit": settings.candidates}
    with pool().connection() as conn:
        rankings = [[r["id"] for r in conn.execute(VECTOR_SQL, params)]]
        if settings.retrieval_mode == "hybrid":
            rankings.append([r["id"] for r in conn.execute(KEYWORD_SQL, params)])
        scores = rrf(*rankings)
        keep = top_k or settings.top_k
        ids = list(scores) if settings.use_reranker else list(scores)[:keep]
        rows = conn.execute(
            f"SELECT c.id, c.document_id, d.filename, c.page, c.text {MINE} AND c.id = ANY(%(ids)s)",
            {"owner": owner, "ids": ids},
        ).fetchall()
    found = {r["id"]: r for r in rows}
    passages = [
        Passage(i, found[i]["document_id"], found[i]["filename"], found[i]["page"], found[i]["text"], scores[i])
        for i in ids if i in found
    ]
    if not settings.use_reranker or not passages:
        return passages
    # The database connection is already released: reranking is the slow part
    for passage, score in zip(passages, models().rerank(text, [search_form(p.text) for p in passages])):
        passage.score = score
    passages.sort(key=lambda p: p.score, reverse=True)
    # Weak evidence: better to say "not found" than to let the model guess
    return [p for p in passages[:keep] if p.score >= settings.min_score]