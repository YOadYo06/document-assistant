import json
import logging
import time
from collections.abc import Iterator
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import llm, metrics, prompt, ratelimit
from app.config import settings
from app.db import pool
from app.retrieval import Passage, retrieve
from app.security import current_user
from app.text import detect_language

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["chat"])


class Question(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class Rating(BaseModel):
    rating: Literal[-1, 1]


def own_conversation(conn, conversation_id: UUID, user: UUID) -> None:
    if not conn.execute(
        "SELECT 1 FROM conversations WHERE id = %s AND user_id = %s", (conversation_id, user)
    ).fetchone():
        raise HTTPException(404, "conversation not found")


@router.post("/conversations", status_code=201)
def create_conversation(user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        return conn.execute("INSERT INTO conversations (user_id) VALUES (%s) RETURNING id", (user,)).fetchone()


@router.get("/conversations")
def list_conversations(user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        return conn.execute(
            """
            SELECT c.id, c.created_at,
                   (SELECT left(content, 60) FROM messages WHERE conversation_id = c.id ORDER BY id LIMIT 1) AS title
            FROM conversations c WHERE c.user_id = %s ORDER BY c.created_at DESC LIMIT 50
            """,
            (user,),
        ).fetchall()


@router.get("/conversations/{conversation_id}/messages")
def history(conversation_id: UUID, user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        own_conversation(conn, conversation_id, user)
        messages = conn.execute(
            "SELECT id, role, content FROM messages WHERE conversation_id = %s ORDER BY id", (conversation_id,)
        ).fetchall()
        citations = conn.execute(
            """
            SELECT ci.message_id, ci.number, d.id AS document_id, d.filename, c.page
            FROM citations ci
            JOIN messages m ON m.id = ci.message_id
            JOIN chunks c ON c.id = ci.chunk_id
            JOIN documents d ON d.id = c.document_id
            WHERE m.conversation_id = %s AND d.owner_id = %s
            ORDER BY ci.number
            """,
            (conversation_id, user),
        ).fetchall()
    for message in messages:
        message["citations"] = [c for c in citations if c["message_id"] == message["id"]]
    return messages


def event(name: str, data: dict) -> str:
    """One Server-Sent Event. JSON keeps newlines inside a single data line."""
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def save_answer(conversation_id: UUID, answer: str, cited: list[tuple[int, Passage]]) -> int:
    with pool().connection() as conn:
        message_id = conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'assistant', %s) RETURNING id",
            (conversation_id, answer),
        ).fetchone()["id"]
        for number, passage in cited:
            # INSERT ... SELECT: if the document was deleted during the answer, nothing is inserted
            conn.execute(
                "INSERT INTO citations (message_id, number, chunk_id) SELECT %s, %s, id FROM chunks WHERE id = %s",
                (message_id, number, passage.chunk_id),
            )
    return message_id


def generate(conversation_id: UUID, question: str, passages: list[Passage], started: float) -> Iterator[str]:
    not_found = prompt.NOT_FOUND[detect_language(question)]
    answer = ""
    if not passages:
        answer = not_found  # do not even call the model: it could only make something up
        yield event("token", {"text": answer})
    else:
        try:
            for piece in llm.stream(prompt.build(question, passages)):
                if not answer:
                    metrics.FIRST_TOKEN.observe(time.perf_counter() - started)
                answer += piece
                yield event("token", {"text": piece})
        except llm.LLMUnavailable as error:
            log.warning("LLM unavailable: %s", error)
            metrics.LLM_ERRORS.inc()
            notice = "\n\nThe language model is unavailable. These are the most relevant passages:\n"
            notice += "\n".join(f"[{n}] {p.text[:300]}" for n, p in enumerate(passages, start=1))
            answer += notice
            yield event("token", {"text": notice})

    cited: list[tuple[int, Passage]] = []
    if passages and not_found not in answer:
        numbers = prompt.cited_numbers(answer, len(passages))
        # Small models sometimes forget to cite: then show what they were given
        numbers = numbers or list(range(1, len(passages) + 1))
        cited = [(n, passages[n - 1]) for n in numbers]
    message_id = save_answer(conversation_id, answer, cited)
    metrics.FULL_ANSWER.observe(time.perf_counter() - started)
    yield event("citations", {"items": [
        {"number": n, "document_id": p.document_id, "filename": p.filename, "page": p.page} for n, p in cited]})
    yield event("done", {"message_id": message_id})


@router.post("/conversations/{conversation_id}/messages")
def ask(conversation_id: UUID, body: Question, user: UUID = Depends(current_user)):
    started = time.perf_counter()
    ratelimit.limit(f"ask:{user}", settings.questions_per_minute)
    with pool().connection() as conn:
        own_conversation(conn, conversation_id, user)
        conn.execute(
            "INSERT INTO messages (conversation_id, role, content) VALUES (%s, 'user', %s)",
            (conversation_id, body.content),
        )
    passages = retrieve(user, body.content)
    # No database connection is held while the model is writing
    return StreamingResponse(generate(conversation_id, body.content, passages, started), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.put("/messages/{message_id}/feedback", status_code=204)
def feedback(message_id: int, body: Rating, user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        saved = conn.execute(
            """
            INSERT INTO feedback (message_id, user_id, rating)
            SELECT m.id, c.user_id, %s FROM messages m JOIN conversations c ON c.id = m.conversation_id
            WHERE m.id = %s AND c.user_id = %s AND m.role = 'assistant'
            ON CONFLICT (message_id, user_id) DO UPDATE SET rating = excluded.rating
            """,
            (body.rating, message_id, user),
        ).rowcount
    if not saved:
        raise HTTPException(404, "message not found")