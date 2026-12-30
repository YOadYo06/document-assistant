from app import ingestion
from app.db import pool
from tests.pdfs import make_pdf, upload


def chunks_of(doc_id):
    with pool().connection() as conn:
        return conn.execute(
            "SELECT page, text, ts_config::text AS lang FROM chunks WHERE document_id = %s ORDER BY position",
            (doc_id,),
        ).fetchall()


def test_upload_is_ingested_with_page_numbers(client, new_user):
    alice = new_user()
    doc_id = upload(client, alice, make_pdf("The office opens at nine.", "Lunch is at noon.")).json()["id"]
    # TestClient runs background tasks before returning, so the document is ready now
    assert client.get(f"/v1/documents/{doc_id}", headers=alice).json()["status"] == "READY"
    assert [(c["page"], c["lang"]) for c in chunks_of(doc_id)] == [(1, "english"), (2, "english")]


def test_processing_twice_does_not_duplicate(client, new_user):
    doc_id = upload(client, new_user(), make_pdf("Only one chunk in this file.")).json()["id"]
    with pool().connection() as conn:
        conn.execute("UPDATE documents SET status = 'UPLOADED' WHERE id = %s", (doc_id,))
    ingestion.process(doc_id)
    assert len(chunks_of(doc_id)) == 1


def test_broken_pdf_is_marked_failed_and_delete_removes_chunks(client, new_user):
    alice = new_user()
    bad = upload(client, alice, b"%PDF-1.7 broken").json()["id"]
    assert client.get(f"/v1/documents/{bad}", headers=alice).json()["status"] == "FAILED"

    good = upload(client, alice, make_pdf("This text will disappear.")).json()["id"]
    client.delete(f"/v1/documents/{good}", headers=alice)
    assert chunks_of(good) == []