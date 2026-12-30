"""Embedding and reranking models. "fake" ones are instant and need no download."""
import hashlib
import re
import threading
from functools import lru_cache

import numpy as np

from app.config import settings

DIMENSIONS = 1024  # bge-m3


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class FakeModels:
    """Bag of words hashed into a vector. Finds shared words, NOT meaning. For tests only."""

    def count_tokens(self, word: str) -> int:
        return 1

    def embed(self, texts: list[str]) -> np.ndarray:
        matrix = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in words(text):
                if len(word) > 2:
                    matrix[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1
            norm = np.linalg.norm(matrix[row])
            matrix[row] = matrix[row] / norm if norm else 1 / np.sqrt(DIMENSIONS)
        return matrix

    def rerank(self, question: str, passages: list[str]) -> list[float]:
        asked = {w for w in words(question) if len(w) > 2}
        return [len(asked & set(words(p))) / max(len(asked), 1) for p in passages]


class HuggingFaceModels:
    def __init__(self) -> None:
        # Imported here so the app runs without PyTorch when MODELS=fake
        import torch
        from sentence_transformers import CrossEncoder, SentenceTransformer

        self.sigmoid = torch.nn.Sigmoid()
        self.embedder = SentenceTransformer(settings.embedding_model)
        self.reranker = CrossEncoder(settings.reranker_model, max_length=1024) if settings.use_reranker else None
        self.lock = threading.Lock()  # one inference at a time: simple and memory-safe

    def count_tokens(self, word: str) -> int:
        return len(self.embedder.tokenizer.tokenize(word))

    def embed(self, texts: list[str]) -> np.ndarray:
        with self.lock:
            return self.embedder.encode(texts, batch_size=16, normalize_embeddings=True)

    def rerank(self, question: str, passages: list[str]) -> list[float]:
        with self.lock:
            scores = self.reranker.predict([(question, p) for p in passages], activation_fn=self.sigmoid)
        return [float(s) for s in scores]


@lru_cache
def models():
    return HuggingFaceModels() if settings.models == "hf" else FakeModels()