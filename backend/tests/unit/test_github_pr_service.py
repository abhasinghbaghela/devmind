import pytest

from app.services.github_pr_service import (
    LLMPRComment,
    LLMPRReviewOutput,
    PRInputError,
    parse_pr_reference,
    verify_pr_review,
)


def test_parse_pr_reference_accepts_number_or_matching_url() -> None:
    """Parses PR numbers and GitHub PR URLs belonging to the same repository."""
    repo_url = "https://github.com/karpathy/micrograd"

    assert parse_pr_reference(repo_url, "15") == ("karpathy", "micrograd", 15)
    assert parse_pr_reference(repo_url, "#15") == ("karpathy", "micrograd", 15)
    assert parse_pr_reference(
        repo_url, "https://github.com/Karpathy/micrograd/pull/15/files"
    ) == ("karpathy", "micrograd", 15)


def test_parse_pr_reference_rejects_mismatched_repo_or_invalid_host() -> None:
    """Rejects PR URLs pointing to a different repository or non-GitHub host."""
    repo_url = "https://github.com/karpathy/micrograd"

    with pytest.raises(PRInputError, match="not this repository"):
        parse_pr_reference(repo_url, "https://github.com/other/repo/pull/9")

    with pytest.raises(PRInputError, match="PR number"):
        parse_pr_reference(repo_url, "https://gitlab.com/karpathy/micrograd/pull/9")

    with pytest.raises(PRInputError, match="positive"):
        parse_pr_reference(repo_url, "0")


def test_verify_pr_review_filters_hallucinated_paths_and_sorts_severity() -> None:
    """Drops comments targeting nonexistent files and orders high severity first."""
    raw = LLMPRReviewOutput(
        summary="  Careful change to auth module.  ",
        overall_risk="medium",
        review_comments=[
            LLMPRComment(
                file_path="app/auth.py",
                severity="low",
                title="Add docstring",
                comment="Public helper lacks docstring.",
                suggestion="Add one-line docstring.",
            ),
            LLMPRComment(
                file_path="app/fake.py",
                severity="high",
                title="Hallucinated comment",
                comment="Should be dropped.",
                suggestion="Drop.",
            ),
            LLMPRComment(
                file_path="app/db.py",
                severity="high",
                title="Breaking schema assumption",
                comment="Caller expects non-null field.",
                suggestion="Add fallback default.",
            ),
        ],
        recommended_checks=["Run pytest tests/integration/test_auth_api.py", ""],
    )

    verified = verify_pr_review(raw, {"app/auth.py", "app/db.py"})

    assert verified.summary == "Careful change to auth module."
    assert verified.overall_risk == "medium"
    assert [c.file_path for c in verified.review_comments] == ["app/db.py", "app/auth.py"]
    assert verified.review_comments[0].severity == "high"
    assert verified.recommended_checks == ["Run pytest tests/integration/test_auth_api.py"]
