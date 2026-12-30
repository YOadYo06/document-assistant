from app.config import settings
from app.retrieval import retrieve
from tests.pdfs import make_pdf, upload
from tests.test_retrieval import user_id


def test_weak_evidence_returns_nothing(client, new_user):
    alice = new_user()
    upload(client, alice, make_pdf("The cafeteria serves soup on Mondays."))
    assert retrieve(user_id(alice), "quantum physics homework deadline") == []


def test_without_reranker_the_fused_order_is_kept(client, new_user, monkeypatch):
    alice = new_user()
    upload(client, alice, make_pdf("The cafeteria serves soup on Mondays."))
    monkeypatch.setattr(settings, "use_reranker", False)
    assert len(retrieve(user_id(alice), "quantum physics homework deadline")) == 1