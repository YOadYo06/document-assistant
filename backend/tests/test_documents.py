from tests.pdfs import make_pdf, upload


def test_upload_list_delete(client, new_user):
    alice = new_user()
    doc = upload(client, alice, make_pdf("hello"), "a.pdf").json()
    assert doc["filename"] == "a.pdf"
    assert [d["id"] for d in client.get("/v1/documents", headers=alice).json()["items"]] == [doc["id"]]
    assert client.delete(f"/v1/documents/{doc['id']}", headers=alice).status_code == 204
    assert client.get(f"/v1/documents/{doc['id']}", headers=alice).status_code == 404


def test_users_cannot_see_or_delete_each_others_documents(client, new_user):
    alice, eve = new_user(), new_user()
    doc_id = upload(client, alice, make_pdf("secret")).json()["id"]
    assert client.get(f"/v1/documents/{doc_id}", headers=eve).status_code == 404
    assert client.delete(f"/v1/documents/{doc_id}", headers=eve).status_code == 404
    assert client.get("/v1/documents", headers=eve).json()["items"] == []


def test_duplicates_and_non_pdf_are_rejected(client, new_user):
    alice = new_user()
    data = make_pdf("same", unique=False)
    assert upload(client, alice, data).status_code == 202
    assert upload(client, alice, data).status_code == 409
    assert upload(client, alice, b"not a pdf").status_code == 415


def test_cursor_pagination(client, new_user):
    alice = new_user()
    ids = [upload(client, alice, make_pdf(str(i))).json()["id"] for i in range(3)]
    first = client.get("/v1/documents?limit=2", headers=alice).json()
    rest = client.get(f"/v1/documents?limit=2&cursor={first['next_cursor']}", headers=alice).json()
    assert [d["id"] for d in first["items"] + rest["items"]] == ids[::-1]