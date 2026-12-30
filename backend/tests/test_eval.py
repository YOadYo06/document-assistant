"""Checks that the evaluation harness works. With fake models the SCORES mean nothing."""
from eval.run_eval import evaluate


def test_harness_runs(client):
    report = evaluate(answers=True)
    assert 0 <= report["recall@5"] <= 1
    assert "citation_accuracy" in report