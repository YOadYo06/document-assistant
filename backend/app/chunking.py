"""Cuts each page into overlapping pieces. A chunk never crosses a page, so a citation is exact."""
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    page: int      # starts at 1, like a PDF viewer
    position: int  # order inside the document
    text: str


def chunk_pages(pages: list[str], count: Callable[[str], int], size: int, overlap: int) -> list[Chunk]:
    """`count` returns the number of tokens of one word, so sizes match the embedding model."""
    if overlap >= size:
        raise ValueError("overlap must be smaller than the chunk size")
    chunks: list[Chunk] = []
    for number, text in enumerate(pages, start=1):
        words = text.split()
        sizes = [count(word) for word in words]
        start = 0
        while start < len(words):
            end, total = start, 0
            while end < len(words) and (total + sizes[end] <= size or end == start):
                total += sizes[end]
                end += 1
            chunks.append(Chunk(number, len(chunks), " ".join(words[start:end])))
            if end == len(words):
                break
            back, kept = end, 0  # step back to repeat about `overlap` tokens
            while back - 1 > start and kept + sizes[back - 1] <= overlap:
                back -= 1
                kept += sizes[back]
            start = back
    return chunks