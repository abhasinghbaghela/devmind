from app.services.review_service import (
    LLMCodeReviewOutput,
    LLMReviewFinding,
    build_code_review_prompt,
    format_numbered_code_slice,
    verify_review_findings,
)


def test_format_numbered_code_slice_preserves_exact_line_numbers() -> None:
    """Slices source code with exact 1-based line numbers."""
    src = "alpha()\nbeta()\ngamma()\ndelta()\n"
    snippet, first_line, last_line = format_numbered_code_slice(
        src, start_line=2, end_line=3
    )

    assert first_line == 2
    assert last_line == 3
    assert "   2 | beta()" in snippet
    assert "   3 | gamma()" in snippet
    assert "alpha()" not in snippet


def test_build_code_review_prompt_wraps_untrusted_code_and_context() -> None:
    """Includes metrics, dependency callers/callees, and untrusted code tags."""
    prompt = build_code_review_prompt(
        file_path="app/risky.py",
        language="python",
        loc=10,
        branch_count=4,
        in_degree=2,
        out_degree=1,
        hotspot_score=55.0,
        numbered_code="   1 | def compute(): pass",
        slice_start=1,
        slice_end=1,
        symbols=[("compute", "function", 1, 1)],
        callers=["app/main.py"],
        callees=["app/utils.py"],
        target_symbol_name="compute",
        focus="edge cases",
    )

    assert "File: app/risky.py (python)" in prompt
    assert "Target symbol: compute" in prompt
    assert "Imported by (callers): app/main.py" in prompt
    assert "Imports (dependencies): app/utils.py" in prompt
    assert "Extra focus requested: edge cases" in prompt
    assert "<untrusted_code>\n   1 | def compute(): pass\n</untrusted_code>" in prompt


def test_verify_review_findings_drops_hallucinated_lines_and_sorts_by_severity() -> None:
    """Filters out out-of-range line references, clamps end_line, and sorts high first."""
    raw = LLMCodeReviewOutput(
        summary="  Found one real issue and one minor note.  ",
        findings=[
            LLMReviewFinding(
                severity="low",
                category="maintainability",
                title="Long condition",
                start_line=4,
                end_line=999,
                explanation="Extract helper.",
                suggestion="Split helper.",
            ),
            LLMReviewFinding(
                severity="high",
                category="bug",
                title="Hallucinated line",
                start_line=50,
                end_line=55,
                explanation="Does not exist.",
                suggestion="Ignore.",
            ),
            LLMReviewFinding(
                severity="high",
                category="security",
                title="Unchecked input",
                start_line=2,
                end_line=1,
                explanation="Missing validation.",
                suggestion="Validate input first.",
            ),
        ],
    )

    verified = verify_review_findings(raw, min_line=1, max_line=6)

    assert verified.summary == "Found one real issue and one minor note."
    assert len(verified.findings) == 2
    assert verified.findings[0].severity == "high"
    assert verified.findings[0].start_line == 2
    assert verified.findings[0].end_line == 2
    assert verified.findings[1].severity == "low"
    assert verified.findings[1].start_line == 4
    assert verified.findings[1].end_line == 6
