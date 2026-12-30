import hashlib
from datetime import datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from psycopg.errors import UniqueViolation

from app import events, ingestion, storage
from app.config import settings
from app.db import pool
from app.security import current_user

router = APIRouter(prefix="/v1/documents", tags=["documents"])

COLUMNS = "id, filename, lang, status, error, created_at"


@router.post("", status_code=202)  # 202 Accepted: stored, but not processed yet
def upload(file: UploadFile, background: BackgroundTasks, user: UUID = Depends(current_user)):
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"file is larger than {settings.max_upload_mb} MB")
    if not data.startswith(b"%PDF-"):  # check the bytes, not the client's Content-Type
        raise HTTPException(415, "only PDF files are accepted")

    doc_id = uuid4()
    key = f"{user}/{doc_id}.pdf"  # never build a storage path from the user's file name
    try:
        with pool().connection() as conn:  # one transaction: if S3 fails, the row is rolled back
            row = conn.execute(
                f"INSERT INTO documents (id, owner_id, filename, s3_key, sha256) "
                f"VALUES (%s, %s, %s, %s, %s) RETURNING {COLUMNS}",
                (doc_id, user, (file.filename or "document.pdf")[:200], key, hashlib.sha256(data).hexdigest()),
            ).fetchone()
            storage.put(key, data)
            if settings.kafka_servers:  # same transaction as the row: the event cannot be lost
                events.add(conn, events.UPLOADED, doc_id, {"document_id": str(doc_id)})
    except UniqueViolation:
        raise HTTPException(409, "you already uploaded this file")
    if not settings.kafka_servers:
        background.add_task(ingestion.process_in_background, doc_id)  # runs after the response is sent
    return row


@router.get("")
def list_documents(cursor: str | None = None, limit: int = 20, user: UUID = Depends(current_user)):
    limit = max(1, min(limit, 50))
    sql = f"SELECT {COLUMNS} FROM documents WHERE owner_id = %s"
    params: list = [user]
    if cursor:  # keyset pagination: "rows older than the last one you saw", never OFFSET
        try:
            created, last_id = cursor.split("_")
            params += [datetime.fromisoformat(created), UUID(last_id)]
        except ValueError:
            raise HTTPException(400, "bad cursor")
        sql += " AND (created_at, id) < (%s, %s)"
    sql += " ORDER BY created_at DESC, id DESC LIMIT %s"
    with pool().connection() as conn:
        rows = conn.execute(sql, [*params, limit]).fetchall()
    next_cursor = None
    if len(rows) == limit:
        last = rows[-1]
        # "Z" instead of "+00:00": a "+" in a URL would be read as a space
        next_cursor = f"{last['created_at'].isoformat().replace('+00:00', 'Z')}_{last['id']}"
    return {"items": rows, "next_cursor": next_cursor}


@router.get("/{doc_id}")
def get_document(doc_id: UUID, user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        row = conn.execute(
            f"SELECT {COLUMNS} FROM documents WHERE id = %s AND owner_id = %s", (doc_id, user)
        ).fetchone()
    if not row:
        raise HTTPException(404, "document not found")  # also for other users' documents
    return row


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: UUID, user: UUID = Depends(current_user)):
    with pool().connection() as conn:
        row = conn.execute(
            "DELETE FROM documents WHERE id = %s AND owner_id = %s RETURNING s3_key", (doc_id, user)
        ).fetchone()
        if row and settings.kafka_servers:
            events.add(conn, events.DELETED, doc_id, {"s3_key": row["s3_key"]})
    if not row:
        raise HTTPException(404, "document not found")
    if not settings.kafka_servers:
        storage.delete(row["s3_key"])