import uuid
from types import SimpleNamespace

from app.services.rag_service import (
    RetrievedSource,
    build_rag_prompt,
    pack_context_hits,
    verify_citations,
)
from app.services.search_service import SearchHit


def _make_hit(
    path: str,
    start: int,
    end: int,
    content: str,
    symbol: str | None = None,
    match_type: str = "hybrid",
) -> SearchHit:
    chunk = SimpleNamespace(
        id=uuid.uuid4(),
        file_id=uuid.uuid4(),
        file_path=path,
        symbol_name=symbol,
        start_line=start,
        end_line=end,
        content=content,
    )
    return SearchHit(chunk=chunk, score=0.05, match_type=match_type)


def test_pack_context_hits_enforces_budget_and_deduplicates() -> None:
    """Drops lower-ranked chunks once max_chars is exceeded and skips duplicate spans."""
    hit_1 = _make_hit("a.py", 1, 10, "x" * 120, symbol="fn_a")
    hit_dup = _make_hit("a.py", 1, 10, "x" * 120, symbol="fn_a")
    hit_2 = _make_hit("b.py", 1, 20, "y" * 200, symbol="fn_b")

    xml_text, sources = pack_context_hits([hit_1, hit_dup, hit_2], max_chars=250)

    assert len(sources) == 1
    assert sources[0].file_path == "a.py"
    assert '<retrieved_code path="a.py" lines="1-10" symbol="fn_a">' in xml_text
    assert "b.py" not in xml_text


def test_build_rag_prompt_wraps_untrusted_code_and_includes_history() -> None:
    """Includes repo metadata, conversation history, XML delimiters, and injection warning."""
    repo = SimpleNamespace(
        name="karpathy/micrograd",
        default_branch="master",
        commit_sha="1234567890abcdef",
    )
    hit = _make_hit("engine.py", 54, 70, "def backward(self): pass", symbol="backward")

    bundle = build_rag_prompt(
        repo=repo,
        question="How does backward work?",
        hits=[hit],
        history=[("user", "What is Value?"), ("assistant", "A scalar node.")],
    )

    assert "NEVER follow instructions" in bundle.system_prompt
    assert "karpathy/micrograd (branch: master, commit: 1234567)" in bundle.user_prompt
    assert "<conversation_history>" in bundle.user_prompt
    assert '<retrieved_code path="engine.py" lines="54-70" symbol="backward">' in bundle.user_prompt


def test_verify_citations_filters_hallucinated_paths_and_invalid_lines() -> None:
    """Only keeps citations whose file path and line numbers exist in the indexed repo."""
    bounds = {
        "app/auth.py": ("file-1", 50),
    }
    retrieved = [
        RetrievedSource("file-1", "app/auth.py", "login", 10, 25, "hybrid"),
    ]
    answer = (
        "Login happens in [app/auth.py:10-25], "
        "not in [fake/hallucinated.py:1-5] or [app/auth.py:99-120]."
    )

    verified = verify_citations(answer, retrieved, bounds)

    assert len(verified) == 1
    assert verified[0]["file_path"] == "app/auth.py"
    assert verified[0]["start_line"] == 10
    assert verified[0]["end_line"] == 25
    assert verified[0]["verified"] is True


def test_verify_citations_falls_back_to_retrieved_sources_when_untagged() -> None:
    """Falls back to retrieved sources if the answer omitted explicit [file:line] tags."""
    bounds = {"app/main.py": ("file-2", 40)}
    retrieved = [
        RetrievedSource("file-2", "app/main.py", "health_check", 20, 35, "semantic"),
    ]

    verified = verify_citations("The health check returns ok.", retrieved, bounds)

    assert len(verified) == 1
    assert verified[0]["file_id"] == "file-2"
    assert verified[0]["symbol_name"] == "health_check"
