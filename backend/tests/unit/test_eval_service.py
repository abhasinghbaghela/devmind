from pathlib import Path

from app.services.eval_service import compute_recall_and_rr, run_benchmark_from_file

BENCHMARK_PATH = Path(__file__).resolve().parents[2] / "evals" / "benchmark_dataset.json"


def test_compute_recall_and_rr_handles_hits_and_misses() -> None:
    """Calculates Hit@K and Reciprocal Rank accurately."""
    assert compute_recall_and_rr({"b.py"}, ["a.py", "b.py", "c.py"], top_k=3) == (1.0, 0.5)
    assert compute_recall_and_rr({"d.py"}, ["a.py", "b.py", "c.py", "d.py"], top_k=3) == (
        0.0,
        0.25,
    )
    assert compute_recall_and_rr({"z.py"}, ["a.py", "b.py"], top_k=3) == (0.0, 0.0)


def test_benchmark_suite_passes_retrieval_and_citation_thresholds() -> None:
    """Verifies Hybrid RRF improves ranking over single-signal baselines and rejects hallucinations."""
    retrieval, citations = run_benchmark_from_file(BENCHMARK_PATH, top_k=3)

    assert retrieval.total_queries == 6
    assert retrieval.hybrid_recall_at_k == 1.0
    assert retrieval.hybrid_mrr >= retrieval.semantic_mrr
    assert citations.valid_retention_rate == 1.0
    assert citations.hallucination_rejection_rate == 1.0
