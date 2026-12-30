import json

from app import prompt
from app.config import settings
from tests.pdfs import make_pdf, upload


def ask(client, headers, question, conversation=None):
    conversation = conversation or client.post("/v1/conversations", headers=headers).json()["id"]
    res = client.post(f"/v1/conversations/{conversation}/messages", headers=headers, json={"content": question})
    events = {}
    text = ""
    for block in res.text.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        data = json.loads(data.removeprefix("data: "))
        if name == "event: token":
            text += data["text"]
        else:
            events[name.removeprefix("event: ")] = data
    return conversation, text, events


def test_answer_has_citation_with_page_and_is_saved(client, new_user):
    alice = new_user()
    upload(client, alice, make_pdf("Welcome.", "Employees get 22 days of annual leave."), "hr.pdf")
    conversation, text, events = ask(client, alice, "How many days of annual leave?")
    assert "22 days" in text
    first = events["citations"]["items"][0]
    assert (first["filename"], first["page"]) == ("hr.pdf", 2)
    history = client.get(f"/v1/conversations/{conversation}/messages", headers=alice).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[1]["citations"][0]["page"] == 2


def test_no_documents_means_not_found_in_the_question_language(client, new_user):
    _, text, events = ask(client, new_user(), "Combien de jours de congé pour le salarié ?")
    assert text == prompt.NOT_FOUND["fr"]
    assert events["citations"]["items"] == []


def test_llm_down_returns_the_passages(client, new_user, monkeypatch):
    alice = new_user()
    upload(client, alice, make_pdf("The printer is on floor three."))
    monkeypatch.setattr(settings, "llm_url", "http://127.0.0.1:1/v1")
    _, text, _ = ask(client, alice, "where is the printer")
    assert "unavailable" in text and "floor three" in text


def test_feedback_and_conversations_are_private(client, new_user):
    alice, eve = new_user(), new_user()
    conversation, _, events = ask(client, alice, "hello there")
    message = events["done"]["message_id"]
    assert client.put(f"/v1/messages/{message}/feedback", headers=alice, json={"rating": 1}).status_code == 204
    assert client.put(f"/v1/messages/{message}/feedback", headers=eve, json={"rating": -1}).status_code == 404
    assert client.get(f"/v1/conversations/{conversation}/messages", headers=eve).status_code == 404


def test_citation_numbers_are_validated():
    assert prompt.cited_numbers("A [2]. B [1, 2] and [9].", available=3) == [2, 1]