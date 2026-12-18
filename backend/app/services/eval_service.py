import json
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.models.code_chunk import CodeChunk
from app.services.rag_service import RetrievedSource, verify_citations
from app.services.search_service import fuse_ranked_chunks


@dataclass(frozen=True)
class RetrievalEvalReport:
    """Aggregate IR metrics comparing Hybrid RRF against semantic and keyword baselines."""

    total_queries: int
    top_k: int
    hybrid_recall_at_k: float
    hybrid_mrr: float
    semantic_recall_at_k: float
    semantic_mrr: float
    keyword_recall_at_k: float
    keyword_mrr: float


@dataclass(frozen=True)
class CitationEvalReport:
    """Precision and hallucination-rejection metrics for verify_citations()."""

    total_cases: int
    valid_retained: int
    total_valid: int
    hallucinations_rejected: int
    total_hallucinations: int
    valid_retention_rate: float
    hallucination_rejection_rate: float


def compute_recall_and_rr(
    expected_paths: set[str],
    ranked_paths: list[str],
    top_k: int = 3,
) -> tuple[float, float]:
    """Compute (hit_at_k, reciprocal_rank) for a single ranked result list."""
    hit = 1.0 if any(path in expected_paths for path in ranked_paths[:top_k]) else 0.0
    rr = 0.0
    for idx, path in enumerate(ranked_paths, start=1):
        if path in expected_paths:
            rr = 1.0 / idx
            break
    return hit, rr


def _make_stub_chunk(
    chunk_id: uuid.UUID,
    repo_id: uuid.UUID,
    file_id: uuid.UUID,
    file_path: str,
    symbol_name: str | None,
) -> CodeChunk:
    return CodeChunk(
        id=chunk_id,
        repo_id=repo_id,
        file_id=file_id,
        file_path=file_path,
        language="python",
        symbol_name=symbol_name,
        chunk_type="function",
        start_line=1,
        end_line=20,
        content=f"def {symbol_name or 'module'}(): pass",
    )


def evaluate_retrieval_benchmark(
    retrieval_cases: list[dict],
    top_k: int = 3,
) -> RetrievalEvalReport:
    """Run production fuse_ranked_chunks() on benchmark rankings and compute Recall@K and MRR."""
    hybrid_hits = 0.0
    hybrid_rr = 0.0
    semantic_hits = 0.0
    semantic_rr = 0.0
    keyword_hits = 0.0
    keyword_rr = 0.0

    repo_id = uuid.uuid4()
    for case in retrieval_cases:
        expected = set(case["expected_paths"])
        all_paths = list(
            dict.fromkeys(case["semantic_ranking"] + case["keyword_ranking"])
        )
        chunks_by_path = {
            path: _make_stub_chunk(
                chunk_id=uuid.uuid4(),
                repo_id=repo_id,
                file_id=uuid.uuid4(),
                file_path=path,
                symbol_name=case.get("symbols", {}).get(path),
            )
            for path in all_paths
        }

        sem_chunks = [chunks_by_path[p] for p in case["semantic_ranking"]]
        kw_chunks = [chunks_by_path[p] for p in case["keyword_ranking"]]
        fused_hits = fuse_ranked_chunks(sem_chunks, kw_chunks, limit=max(top_k, 5))
        fused_paths = [hit.chunk.file_path for hit in fused_hits]

        h_hit, h_rr = compute_recall_and_rr(expected, fused_paths, top_k=top_k)
        s_hit, s_rr = compute_recall_and_rr(expected, case["semantic_ranking"], top_k=top_k)
        k_hit, k_rr = compute_recall_and_rr(expected, case["keyword_ranking"], top_k=top_k)

        hybrid_hits += h_hit
        hybrid_rr += h_rr
        semantic_hits += s_hit
        semantic_rr += s_rr
        keyword_hits += k_hit
        keyword_rr += k_rr

    count = max(1, len(retrieval_cases))
    return RetrievalEvalReport(
        total_queries=len(retrieval_cases),
        top_k=top_k,
        hybrid_recall_at_k=round(hybrid_hits / count, 4),
        hybrid_mrr=round(hybrid_rr / count, 4),
        semantic_recall_at_k=round(semantic_hits / count, 4),
        semantic_mrr=round(semantic_rr / count, 4),
        keyword_recall_at_k=round(keyword_hits / count, 4),
        keyword_mrr=round(keyword_rr / count, 4),
    )


def evaluate_citation_benchmark(citation_cases: list[dict]) -> CitationEvalReport:
    """Measure valid-citation retention and hallucination rejection in verify_citations()."""
    valid_retained = 0
    total_valid = 0
    hallucinations_rejected = 0
    total_hallucinations = 0

    for case in citation_cases:
        file_bounds = {
            path: (str(uuid.uuid4()), int(loc))
            for path, loc in case["file_bounds"].items()
        }
        sources = [
            RetrievedSource(
                file_id=file_bounds.get(src["file_path"], ("missing", 1))[0],
                file_path=src["file_path"],
                symbol_name=src.get("symbol_name"),
                start_line=int(src["start_line"]),
                end_line=int(src["end_line"]),
                match_type="hybrid",
            )
            for src in case.get("retrieved_sources", [])
        ]

        verified = verify_citations(
            answer_text=case["answer_text"],
            retrieved_sources=sources,
            file_bounds_by_path=file_bounds,
        )
        verified_spans = {
            (item["file_path"], item["start_line"], item["end_line"])
            for item in verified
        }

        for expected in case.get("expected_valid", []):
            total_valid += 1
            span = (
                expected["file_path"],
                int(expected["start_line"]),
                int(expected["end_line"]),
            )
            if span in verified_spans:
                valid_retained += 1

        for bad in case.get("expected_rejected", []):
            total_hallucinations += 1
            span = (bad["file_path"], int(bad["start_line"]), int(bad["end_line"]))
            if span not in verified_spans:
                hallucinations_rejected += 1

    retention_rate = round(valid_retained / total_valid, 4) if total_valid else 1.0
    rejection_rate = (
        round(hallucinations_rejected / total_hallucinations, 4)
        if total_hallucinations
        else 1.0
    )

    return CitationEvalReport(
        total_cases=len(citation_cases),
        valid_retained=valid_retained,
        total_valid=total_valid,
        hallucinations_rejected=hallucinations_rejected,
        total_hallucinations=total_hallucinations,
        valid_retention_rate=retention_rate,
        hallucination_rejection_rate=rejection_rate,
    )


def run_benchmark_from_file(
    dataset_path: Path,
    top_k: int = 3,
) -> tuple[RetrievalEvalReport, CitationEvalReport]:
    """Load the JSON benchmark suite and evaluate both retrieval and citation grounding."""
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    retrieval_report = evaluate_retrieval_benchmark(payload["retrieval_cases"], top_k=top_k)
    citation_report = evaluate_citation_benchmark(payload["citation_cases"])
    return retrieval_report, citation_report
