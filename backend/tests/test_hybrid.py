from app.fusion import rrf
from app.retrieval import retrieve
from tests.pdfs import make_pdf, upload
from tests.test_retrieval import user_id


def test_rrf_prefers_items_found_by_both_searches():
    assert list(rrf([1, 2, 3], [3, 4]))[0] == 3


def test_keyword_search_finds_an_exact_code_with_french_word_forms(client, new_user):
    alice = new_user()
    upload(client, alice, make_pdf("Les salariés doivent déclarer les absences.",
                                   "La référence du formulaire est ZX-4471."))
    assert retrieve(user_id(alice), "formulaire ZX-4471")[0].page == 2