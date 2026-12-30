"""Measures retrieval and answers on eval/questions.jsonl.

    python -m eval.run_eval              # retrieval only: recall@5 and MRR
    python -m eval.run_eval --answers    # also ask the LLM: citations, not-found, latency
"""
import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path
from uuid import uuid4

from app import ingestion, llm, prompt, storage
from app.config import settings
from app.db import migrate, pool
from app.retrieval import retrieve
from app.text import detect_language
from eval.corpus_pdf import CORPUS, build

QUESTIONS = Path(__file__).parent / "questions.jsonl"


def load_corpus():
    """A throw-away user owns the corpus. Returns (user_id, {document_id: name})."""
    names = {}
    with pool().connection() as conn:
        user = conn.execute("INSERT INTO users (email, password_hash) VALUES (%s, 'x') RETURNING id",
                            (f"eval-{uuid4().hex}@local",)).fetchone()["id"]
    for source in sorted(CORPUS.glob("*.txt")):
        data = build(source)
        key = f"{user}/{source.stem}.pdf"
        storage.put(key, data)
        with pool().connection() as conn:
            doc = conn.execute(
                "INSERT INTO documents (owner_id, filename, s3_key, sha256) VALUES (%s, %s, %s, %s) RETURNING id",
                (user, f"{source.stem}.pdf", key, hashlib.sha256(data).hexdigest())).fetchone()["id"]
        ingestion.process(doc)
        names[doc] = source.stem
    return user, names


def p95(values):
    return statistics.quantiles(values, n=20)[-1]


def evaluate(answers: bool = False) -> dict:
    migrate()
    storage.create_bucket()
    user, names = load_corpus()
    rows = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]
    ranks, per_language, cited_right, refused, first, full = [], {}, [], [], [], []
    try:
        for row in rows:
            start = time.perf_counter()
            passages = retrieve(user, row["question"])
            if row["doc"]:
                found = [(names[p.document_id], p.page) for p in passages]
                target = (row["doc"], row["page"])
                rank = found.index(target) + 1 if target in found else 0
                ranks.append(rank)
                per_language.setdefault(row["lang"], []).append(bool(rank))
                if not rank:
                    print(f"  missed: {row['question']}")
            if not answers:
                continue
            answer = ""
            if passages:
                for piece in llm.stream(prompt.build(row["question"], passages)):
                    if not answer:
                        first.append(time.perf_counter() - start)
                    answer += piece
            full.append(time.perf_counter() - start)
            said_not_found = not passages or prompt.NOT_FOUND[detect_language(row["question"])] in answer
            if row["doc"]:
                numbers = [] if said_not_found else prompt.cited_numbers(answer, len(passages))
                cited = [(names[passages[n - 1].document_id], passages[n - 1].page) for n in numbers]
                cited_right.append((row["doc"], row["page"]) in cited)
            else:
                refused.append(said_not_found)
    finally:
        with pool().connection() as conn:  # cascades to documents and chunks
            conn.execute("DELETE FROM users WHERE id = %s", (user,))

    report = {
        "settings": f"models={settings.models} mode={settings.retrieval_mode} rerank={settings.use_reranker}",
        "recall@5": round(sum(1 for r in ranks if r) / len(ranks), 3),
        "mrr": round(sum(1 / r for r in ranks if r) / len(ranks), 3),
        "recall_by_language": {k: round(sum(v) / len(v), 3) for k, v in sorted(per_language.items())},
    }
    if answers:
        report |= {
            "citation_accuracy": round(sum(cited_right) / len(cited_right), 3),
            "not_found_accuracy": round(sum(refused) / len(refused), 3) if refused else None,
            "first_token_p95_s": round(p95(first), 2) if len(first) > 1 else None,
            "full_answer_p95_s": round(p95(full), 2),
        }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--answers", action="store_true")
    print(json.dumps(evaluate(parser.parse_args().answers), indent=2))
    pool().close()