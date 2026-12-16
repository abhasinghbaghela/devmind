import uuid
from types import SimpleNamespace

from app.services.search_service import extract_query_terms, fuse_ranked_chunks


def _fake_chunk(name: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), symbol_name=name)


def test_extract_query_terms_removes_stopwords_and_keeps_identifiers() -> None:
    """Keeps meaningful code identifiers while dropping common question stopwords."""
    terms = extract_query_terms("How does verify_password work in auth_service.py?")
    assert terms == ["verify_password", "auth_service.py"]


def test_fuse_ranked_chunks_prioritizes_hybrid_overlap() -> None:
    """A chunk appearing in both semantic and keyword lists ranks first via RRF."""
    c_semantic_only = _fake_chunk("semantic_only")
    c_both = _fake_chunk("both_match")
    c_keyword_only = _fake_chunk("keyword_only")

    hits = fuse_ranked_chunks(
        semantic_chunks=[c_semantic_only, c_both],  # c_both is rank 2 semantically
        keyword_chunks=[c_keyword_only, c_both],    # c_both is rank 2 by keyword
        limit=5,
    )

    assert [h.chunk.symbol_name for h in hits] == [
        "both_match",
        "semantic_only",
        "keyword_only",
    ]
    assert hits[0].match_type == "hybrid"
    assert hits[1].match_type == "semantic"
    assert hits[2].match_type == "keyword"
