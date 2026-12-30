from uuid import UUID

import jwt

from app.retrieval import retrieve
from tests.pdfs import make_pdf, upload


def user_id(headers) -> UUID:
    token = headers["Authorization"].split()[1]
    return UUID(jwt.decode(token, options={"verify_signature": False})["sub"])


def test_finds_the_right_page(client, new_user):
    alice = new_user()
    upload(client, alice, make_pdf("The office opens at nine.", "Employees get 22 days of annual leave."))
    assert retrieve(user_id(alice), "how many days of annual leave")[0].page == 2


def test_never_returns_another_users_chunks(client, new_user):
    alice, eve = new_user(), new_user()
    upload(client, alice, make_pdf("The secret launch code is banana."))
    assert retrieve(user_id(eve), "secret launch code banana") == []


def test_deleted_documents_are_never_returned(client, new_user):
    alice = new_user()
    doc_id = upload(client, alice, make_pdf("Temporary parking rules apply.")).json()["id"]
    client.delete(f"/v1/documents/{doc_id}", headers=alice)
    assert retrieve(user_id(alice), "parking rules") == []