import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.bug_investigation_service import (
    LLMBugInvestigationOutput,
    LLMSuspectLocation,
)
from app.services.git_service import ClonedRepoSnapshot, RepoFileData
from app.services.github_pr_service import (
    GitHubPRSnapshot,
    LLMPRComment,
    LLMPRReviewOutput,
    PRChangedFile,
)
from app.services.llm_service import LLMError
from app.services.review_service import LLMCodeReviewOutput, LLMReviewFinding
from app.services.test_gen_service import LLMGeneratedTestCase, LLMTestGenOutput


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

    # AST-guided unit test candidate generation (safe mode)
    monkeypatch.setattr(
        "app.services.test_gen_service.generate_structured_json",
        lambda system_prompt, user_prompt, response_schema: LLMTestGenOutput(
            summary="Covers valid and invalid token checks.",
            framework="pytest",
            test_cases=[
                LLMGeneratedTestCase(
                    name="test_check_valid",
                    category="normal",
                    description="Accepts valid token.",
                    covered_branch_line=2,
                )
            ],
            mock_targets=[],
            test_code="def test_check_valid():\n    assert True\n",
        ),
    )
    tg_res = client.post(
        f"/api/repositories/{repo_id}/files/{file_id}/generate-tests",
        json={"focus": "token validation"},
        headers=owner_headers,
    )
    assert tg_res.status_code == 200
    tg_body = tg_res.json()
    assert tg_body["framework"] == "pytest"
    assert tg_body["syntax_valid"] is True
    assert tg_body["suggested_test_path"] == "tests/unit/test_auth.py"
    assert len(tg_body["detected_branches"]) == 1
    assert "never auto-executed" in tg_body["execution_notice"].lower()
    assert (
        client.post(
            f"/api/repositories/{repo_id}/files/{file_id}/generate-tests",
            headers=other_headers,
        ).status_code
        == 404
    )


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


def test_blast_radius_and_analyze_pr_endpoints(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Computes dependency blast radius offline and analyzes GitHub PR diffs with verified AI review."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="d" * 40,
        files=[
            RepoFileData(
                path="app/db.py",
                language="python",
                loc=4,
                content="def get_conn():\n    return 'conn'\n",
            ),
            RepoFileData(
                path="app/service.py",
                language="python",
                loc=4,
                content="from app.db import get_conn\n\ndef load():\n    return get_conn()\n",
            ),
            RepoFileData(
                path="app/routes.py",
                language="python",
                loc=4,
                content="from app.service import load\n\ndef endpoint():\n    return load()\n",
            ),
            RepoFileData(
                path="tests/test_service.py",
                language="python",
                loc=4,
                content="from app.service import load\n\ndef test_load():\n    assert load() == 'conn'\n",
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

    owner_headers = _register_and_login(client, "pr_owner@example.com")
    other_headers = _register_and_login(client, "pr_other@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/pr_demo"},
        headers=owner_headers,
    ).json()["id"]

    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze",
            headers=owner_headers,
        ).status_code
        == 202
    )

    # Offline blast radius simulation for app/db.py
    br_res = client.post(
        f"/api/repositories/{repo_id}/blast-radius",
        json={"changed_paths": ["app/db.py"]},
        headers=owner_headers,
    )
    assert br_res.status_code == 200
    br = br_res.json()
    assert br["changed_files"] == ["app/db.py"]
    assert [item["path"] for item in br["direct_impacted"]] == ["app/service.py"]
    assert {item["path"] for item in br["transitive_impacted"]} == {
        "app/routes.py",
        "tests/test_service.py",
    }
    assert br["impacted_tests"] == ["tests/test_service.py"]

    # Reject mismatched PR URL belonging to another repo
    bad_pr = client.post(
        f"/api/repositories/{repo_id}/analyze-pr",
        json={"pr_input": "https://github.com/someone/else/pull/5"},
        headers=owner_headers,
    )
    assert bad_pr.status_code == 422

    # Mock GitHub API fetch + Gemini PR review
    monkeypatch.setattr(
        "app.api.insights.fetch_github_pull_request",
        lambda owner, repo_name, pr_num: GitHubPRSnapshot(
            pr_number=pr_num,
            title="Update connection pool helper",
            author="danish",
            state="open",
            html_url=f"https://github.com/{owner}/{repo_name}/pull/{pr_num}",
            base_branch="main",
            head_branch="feat/pool",
            changed_files=[
                PRChangedFile(
                    filename="app/db.py",
                    status="modified",
                    additions=3,
                    deletions=1,
                    patch="@@ -1,2 +1,4 @@\n def get_conn():\n-    return 'conn'\n+    return 'pooled'",
                )
            ],
        ),
    )

    def fake_pr_llm(
        system_prompt: str,
        user_prompt: str,
        response_schema,
    ):
        assert "Update connection pool helper" in user_prompt
        assert "app/service.py" in user_prompt
        return LLMPRReviewOutput(
            summary="Changing get_conn() return value affects app/service.py and tests.",
            overall_risk="medium",
            review_comments=[
                LLMPRComment(
                    file_path="app/db.py",
                    severity="medium",
                    title="Contract change in get_conn",
                    comment="test_service.py asserts 'conn'.",
                    suggestion="Update callers and assertions for the new pooled value.",
                ),
                LLMPRComment(
                    file_path="app/imaginary.py",
                    severity="high",
                    title="Hallucinated file",
                    comment="Must be stripped.",
                    suggestion="Strip.",
                ),
            ],
            recommended_checks=["Run pytest tests/test_service.py"],
        )

    monkeypatch.setattr(
        "app.services.github_pr_service.generate_structured_json",
        fake_pr_llm,
    )

    pr_res = client.post(
        f"/api/repositories/{repo_id}/analyze-pr",
        json={"pr_input": "7"},
        headers=owner_headers,
    )
    assert pr_res.status_code == 200
    pr_body = pr_res.json()
    assert pr_body["pr_number"] == 7
    assert pr_body["title"] == "Update connection pool helper"
    assert pr_body["blast_radius"]["total_impacted_files"] == 3
    assert pr_body["changed_files"][0]["touched_symbols"] == ["get_conn"]
    assert pr_body["risk_intelligence"]["risk_score"] > 0
    assert len(pr_body["risk_intelligence"]["factors"]) == 4
    assert pr_body["risk_intelligence"]["missing_test_coverage_files"] == ["app/db.py"]
    assert any(
        rec["action"] == "re_run" and rec["target_path"] == "tests/test_service.py"
        for rec in pr_body["risk_intelligence"]["recommended_tests"]
    )
    assert any(
        rec["action"] == "add_test" and rec["target_path"] == "tests/unit/test_db.py"
        for rec in pr_body["risk_intelligence"]["recommended_tests"]
    )
    assert len(pr_body["ai_review"]["review_comments"]) == 1
    assert pr_body["ai_review"]["review_comments"][0]["file_path"] == "app/db.py"

    # Cross-user ownership checks
    assert (
        client.post(
            f"/api/repositories/{repo_id}/blast-radius",
            json={"changed_paths": ["app/db.py"]},
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze-pr",
            json={"pr_input": "7"},
            headers=other_headers,
        ).status_code
        == 404
    )
