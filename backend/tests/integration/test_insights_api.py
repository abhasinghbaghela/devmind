import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.bug_investigation_service import (
    LLMBugInvestigationOutput,
    LLMSuspectLocation,
)
from app.services.git_service import ClonedRepoSnapshot, RepoFileData
from app.services.llm_service import LLMError
from app.services.review_service import LLMCodeReviewOutput, LLMReviewFinding


def _register_and_login(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123"},
    )
    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": "password123"},
    )
    return {"Authorization": f"Bearer {login_res.json()['access_token']}"}


def test_coverage_insights_returns_400_before_analysis_200_after_and_enforces_ownership(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Computes static test coverage insights from indexed files and enforces ownership."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="a" * 40,
        files=[
            RepoFileData(
                path="app/__init__.py",
                language="python",
                loc=1,
                content="",
            ),
            RepoFileData(
                path="app/core.py",
                language="python",
                loc=6,
                content=(
                    "from app.risky import compute\n\n"
                    "def run(x):\n"
                    "    if x > 0:\n"
                    "        return compute(x)\n"
                    "    return 0\n"
                ),
            ),
            RepoFileData(
                path="app/risky.py",
                language="python",
                loc=9,
                content=(
                    "def compute(n):\n"
                    "    if n > 10:\n"
                    "        return n * 2\n"
                    "    if n > 5:\n"
                    "        return n + 1\n"
                    "    if n < 0:\n"
                    "        return 0\n"
                    "    return n\n"
                ),
            ),
            RepoFileData(
                path="tests/conftest.py",
                language="python",
                loc=2,
                content="# shared fixtures\n",
            ),
            RepoFileData(
                path="tests/test_core.py",
                language="python",
                loc=4,
                content="from app.core import run\n\ndef test_run():\n    assert run(1) == 1\n",
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshot,
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            [0.1] * EMBEDDING_DIMENSIONS for _ in texts
        ],
    )

    owner_headers = _register_and_login(client, "cov_owner@example.com")
    other_headers = _register_and_login(client, "cov_other@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/coverage_demo"},
        headers=owner_headers,
    ).json()["id"]

    # Unanalyzed repository returns 400
    assert (
        client.get(
            f"/api/repositories/{repo_id}/coverage-insights",
            headers=owner_headers,
        ).status_code
        == 400
    )

    # Analyze repository (test fixture runs job synchronously)
    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze",
            headers=owner_headers,
        ).status_code
        == 202
    )

    res = client.get(
        f"/api/repositories/{repo_id}/coverage-insights",
        headers=owner_headers,
    )
    assert res.status_code == 200
    data = res.json()

    assert data["total_source_files"] == 2
    assert data["total_test_files"] == 1
    assert data["tested_source_files"] == 1
    assert data["untested_source_files"] == 1
    assert data["coverage_ratio_pct"] == 50.0
    assert data["test_files"] == ["tests/test_core.py"]

    assert [item["path"] for item in data["covered_files"]] == ["app/core.py"]
    assert data["covered_files"][0]["matched_tests"] == ["tests/test_core.py"]
    assert [item["path"] for item in data["untested_hotspots"]] == ["app/risky.py"]
    assert data["untested_hotspots"][0]["in_degree"] == 1

    # Cross-user isolation
    assert (
        client.get(
            f"/api/repositories/{repo_id}/coverage-insights",
            headers=other_headers,
        ).status_code
        == 404
    )


def test_review_file_returns_verified_findings_and_handles_llm_errors(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runs structured AI code review, filters invalid line ranges, and maps LLMError to 502."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="b" * 40,
        files=[
            RepoFileData(
                path="app/auth.py",
                language="python",
                loc=5,
                content=(
                    "def check(token):\n"
                    "    if token == 'secret':\n"
                    "        return True\n"
                    "    return False\n"
                ),
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshot,
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            [0.1] * EMBEDDING_DIMENSIONS for _ in texts
        ],
    )

    owner_headers = _register_and_login(client, "rev_owner@example.com")
    other_headers = _register_and_login(client, "rev_other@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/review_demo"},
        headers=owner_headers,
    ).json()["id"]

    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze",
            headers=owner_headers,
        ).status_code
        == 202
    )

    files = client.get(
        f"/api/repositories/{repo_id}/files",
        headers=owner_headers,
    ).json()
    file_id = files[0]["id"]

    def fake_structured(
        system_prompt: str,
        user_prompt: str,
        response_schema,
    ):
        return LLMCodeReviewOutput(
            summary="Hardcoded secret check detected.",
            findings=[
                LLMReviewFinding(
                    severity="high",
                    category="security",
                    title="Hardcoded secret comparison",
                    start_line=2,
                    end_line=3,
                    explanation="Comparing tokens against a literal secret is unsafe.",
                    suggestion="Load secrets from environment config and use hmac.compare_digest.",
                ),
                LLMReviewFinding(
                    severity="low",
                    category="bug",
                    title="Nonexistent line",
                    start_line=99,
                    end_line=100,
                    explanation="Should be dropped.",
                    suggestion="Drop.",
                ),
            ],
        )

    monkeypatch.setattr(
        "app.services.review_service.generate_structured_json",
        fake_structured,
    )

    res = client.post(
        f"/api/repositories/{repo_id}/files/{file_id}/review",
        json={"focus": "security"},
        headers=owner_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["path"] == "app/auth.py"
    assert body["summary"] == "Hardcoded secret check detected."
    assert len(body["findings"]) == 1
    assert body["findings"][0]["severity"] == "high"
    assert body["findings"][0]["start_line"] == 2

    # Ownership check
    assert (
        client.post(
            f"/api/repositories/{repo_id}/files/{file_id}/review",
            headers=other_headers,
        ).status_code
        == 404
    )

    # LLM failure maps to 502 Bad Gateway
    def fail_structured(
        system_prompt: str,
        user_prompt: str,
        response_schema,
    ):
        raise LLMError("quota exceeded")

    monkeypatch.setattr(
        "app.services.review_service.generate_structured_json",
        fail_structured,
    )
    err_res = client.post(
        f"/api/repositories/{repo_id}/files/{file_id}/review",
        headers=owner_headers,
    )
    assert err_res.status_code == 502


def test_investigate_bug_parses_traceback_verifies_locations_and_checks_ownership(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Matches traceback frames, runs hybrid search + structured LLM, and verifies suspect spans."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="c" * 40,
        files=[
            RepoFileData(
                path="app/math_ops.py",
                language="python",
                loc=5,
                content=(
                    "def average(total, count):\n"
                    "    return total / count\n"
                    "\n"
                    "def run():\n"
                    "    return average(10, 0)\n"
                ),
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.clone_and_scan_repository",
        lambda _url: snapshot,
    )
    monkeypatch.setattr(
        "app.services.ingestion_service.embed_texts",
        lambda texts, task_type="RETRIEVAL_DOCUMENT": [
            [0.1] * EMBEDDING_DIMENSIONS for _ in texts
        ],
    )
    monkeypatch.setattr(
        "app.services.search_service.embed_query",
        lambda _q: [0.1] * EMBEDDING_DIMENSIONS,
    )

    owner_headers = _register_and_login(client, "bug_owner@example.com")
    other_headers = _register_and_login(client, "bug_other@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/bug_demo"},
        headers=owner_headers,
    ).json()["id"]

    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze",
            headers=owner_headers,
        ).status_code
        == 202
    )

    def fake_bug_llm(
        system_prompt: str,
        user_prompt: str,
        response_schema,
    ):
        assert "average(total, count)" in user_prompt
        return LLMBugInvestigationOutput(
            likely_root_cause="average() divides by count without checking for zero.",
            confidence="high",
            suspect_locations=[
                LLMSuspectLocation(
                    file_path="app/math_ops.py",
                    start_line=2,
                    end_line=2,
                    reason="Performs unchecked division total / count.",
                ),
                LLMSuspectLocation(
                    file_path="app/nonexistent.py",
                    start_line=1,
                    end_line=2,
                    reason="Should be filtered out.",
                ),
            ],
            investigation_steps=["Check callers of average() when list is empty."],
            suggested_fix="Raise ValueError or return 0.0 when count == 0.",
        )

    monkeypatch.setattr(
        "app.services.bug_investigation_service.generate_structured_json",
        fake_bug_llm,
    )

    res = client.post(
        f"/api/repositories/{repo_id}/investigate-bug",
        json={
            "error_text": (
                'Traceback (most recent call last):\n'
                '  File "/app/app/math_ops.py", line 2, in average\n'
                'ZeroDivisionError: division by zero'
            )
        },
        headers=owner_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["matched_traceback_files"] == ["app/math_ops.py"]
    assert body["confidence"] == "high"
    assert len(body["suspect_locations"]) == 1
    assert body["suspect_locations"][0]["file_path"] == "app/math_ops.py"
    assert body["suspect_locations"][0]["start_line"] == 2

    # Ownership check
    assert (
        client.post(
            f"/api/repositories/{repo_id}/investigate-bug",
            json={"error_text": "ZeroDivisionError"},
            headers=other_headers,
        ).status_code
        == 404
    )
