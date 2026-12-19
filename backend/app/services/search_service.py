import re
import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.code_chunk import CodeChunk
from app.services.embedding_service import EmbeddingError, embed_query

RRF_K = 60
STOPWORDS = frozenset({
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "do",
    "does",
    "explain",
    "find",
    "for",
    "from",
    "get",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "show",
    "that",
    "the",
    "this",
    "to",
    "use",
    "used",
    "what",
    "where",
    "which",
    "why",
    "with",
    "work",
})


@dataclass(frozen=True)
class SearchHit:
    """Single ranked code chunk returned by hybrid search."""

    chunk: CodeChunk
    score: float
    match_type: str  # "hybrid" | "semantic" | "keyword"


def extract_query_terms(query: str) -> list[str]:
    """Extract meaningful identifier/path tokens from a search query."""
    raw_tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_./-]{1,}", query)
    terms: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        lowered = token.lower()
        if lowered in STOPWORDS or lowered in seen:
            continue
        seen.add(lowered)
        terms.append(token)
    return terms[:5]


def fuse_ranked_chunks(
    semantic_chunks: list[CodeChunk],
    keyword_chunks: list[CodeChunk],
    limit: int = 8,
) -> list[SearchHit]:
    """Combine semantic and keyword rankings using Reciprocal Rank Fusion (RRF)."""
    scores: dict[uuid.UUID, float] = {}
    chunks_by_id: dict[uuid.UUID, CodeChunk] = {}
    in_semantic: set[uuid.UUID] = set()
    in_keyword: set[uuid.UUID] = set()

    for rank, chunk in enumerate(semantic_chunks, start=1):
        chunks_by_id[chunk.id] = chunk
        in_semantic.add(chunk.id)
        scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (RRF_K + rank)

    for rank, chunk in enumerate(keyword_chunks, start=1):
        chunks_by_id[chunk.id] = chunk
        in_keyword.add(chunk.id)
        scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (RRF_K + rank)

    ranked_ids = sorted(scores.keys(), key=lambda cid: scores[cid], reverse=True)[:limit]
    hits: list[SearchHit] = []
    for cid in ranked_ids:
        if cid in in_semantic and cid in in_keyword:
            match_type = "hybrid"
        elif cid in in_semantic:
            match_type = "semantic"
        else:
            match_type = "keyword"
        hits.append(
            SearchHit(
                chunk=chunks_by_id[cid],
                score=round(scores[cid], 6),
                match_type=match_type,
            )
        )
    return hits


def hybrid_search_repository(
    repo_id: uuid.UUID,
    query: str,
    db: Session,
    limit: int = 8,
) -> list[SearchHit]:
    """Search repository code chunks using pgvector similarity + SQL symbol/text match."""
    candidate_limit = max(limit * 3, 20)
    semantic_chunks: list[CodeChunk] = []

    try:
        query_vector = embed_query(query)
    except EmbeddingError:
        query_vector = None

    if query_vector is not None:
        semantic_stmt = (
            select(CodeChunk)
            .where(CodeChunk.repo_id == repo_id, CodeChunk.embedding.is_not(None))
            .order_by(CodeChunk.embedding.cosine_distance(query_vector).asc())
            .limit(candidate_limit)
        )
        semantic_chunks = list(db.scalars(semantic_stmt).all())

    terms = extract_query_terms(query)
    if not terms and query_vector is None:
        terms = [tok for tok in re.findall(r"[A-Za-z0-9_./-]{2,}", query)][:5]
    keyword_chunks: list[CodeChunk] = []
    if terms:
        conditions = []
        for term in terms:
            pattern = f"%{term}%"
            conditions.append(CodeChunk.symbol_name.ilike(pattern))
            conditions.append(CodeChunk.file_path.ilike(pattern))
            conditions.append(CodeChunk.content.ilike(pattern))

        # Prioritize chunks whose symbol_name directly matches a query token
        symbol_match_priority = or_(
            *[CodeChunk.symbol_name.ilike(f"%{term}%") for term in terms]
        )
        keyword_stmt = (
            select(CodeChunk)
            .where(CodeChunk.repo_id == repo_id, or_(*conditions))
            .order_by(
                func.coalesce(symbol_match_priority, False).desc(),
                CodeChunk.start_line.asc(),
            )
            .limit(candidate_limit)
        )
        keyword_chunks = list(db.scalars(keyword_stmt).all())

    return fuse_ranked_chunks(semantic_chunks, keyword_chunks, limit=limit)
