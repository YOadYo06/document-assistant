from app.chunking import chunk_pages


def one(_: str) -> int:
    return 1


def test_overlap_and_page_numbers():
    pages = [" ".join(f"a{i}" for i in range(10)), "b0 b1"]
    chunks = chunk_pages(pages, one, size=4, overlap=1)
    assert [c.text for c in chunks] == ["a0 a1 a2 a3", "a3 a4 a5 a6", "a6 a7 a8 a9", "b0 b1"]
    assert [c.page for c in chunks] == [1, 1, 1, 2]
    assert [c.position for c in chunks] == [0, 1, 2, 3]


def test_empty_pages_give_no_chunks_and_huge_words_do_not_loop():
    assert chunk_pages(["", "  "], one, size=4, overlap=1) == []
    assert len(chunk_pages(["x y z"], lambda _: 100, size=4, overlap=1)) == 3