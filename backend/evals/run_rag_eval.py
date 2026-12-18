import json
import sys
from dataclasses import asdict
from pathlib import Path

from app.services.eval_service import run_benchmark_from_file

DEFAULT_DATASET = Path(__file__).resolve().parent / "benchmark_dataset.json"


def main() -> int:
    """Run DevMind's offline RAG retrieval + citation grounding benchmark."""
    retrieval, citations = run_benchmark_from_file(DEFAULT_DATASET, top_k=3)
    report = {
        "retrieval": asdict(retrieval),
        "citations": asdict(citations),
    }
    print(json.dumps(report, indent=2))

    if retrieval.hybrid_recall_at_k < 0.9:
        print("FAIL: hybrid_recall_at_k dropped below 0.90", file=sys.stderr)
        return 1
    if citations.hallucination_rejection_rate < 1.0:
        print("FAIL: hallucination_rejection_rate dropped below 1.00", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
