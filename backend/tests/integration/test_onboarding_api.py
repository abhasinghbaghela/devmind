import pytest
from fastapi.testclient import TestClient

from app.models.code_chunk import EMBEDDING_DIMENSIONS
from app.services.git_service import ClonedRepoSnapshot, RepoFileData
from app.services.onboarding_service import (
    LLMExecutionFlowStep,
    LLMOnboardingCitation,
    LLMOnboardingOutput,
)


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


def test_onboarding_blueprint_and_verified_guide_endpoints(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Returns entry points, safe env variable names, reading path, and verified AI walkthrough."""
    snapshot = ClonedRepoSnapshot(
        branch="main",
        commit_sha="e" * 40,
        files=[
            RepoFileData(
                path="app/main.py",
                language="python",
                loc=8,
                content=(
                    "import os\n"
                    "from fastapi import FastAPI\n"
                    "from app.service import run_task\n\n"
                    "API_TOKEN = os.getenv('SERVICE_API_KEY', 'super-secret-literal')\n"
                    "app = FastAPI()\n\n"
                    "def endpoint():\n"
                    "    return run_task()\n"
                ),
            ),
            RepoFileData(
                path="app/service.py",
                language="python",
                loc=4,
                content="def run_task():\n    return {'ok': True}\n",
            ),
            RepoFileData(
                path="tests/test_main.py",
                language="python",
                loc=4,
                content="from app.main import endpoint\n\ndef test_ep():\n    assert endpoint()['ok']\n",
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

    owner_headers = _register_and_login(client, "onboard_owner@example.com")
    other_headers = _register_and_login(client, "onboard_other@example.com")

    repo_id = client.post(
        "/api/repositories",
        json={"github_url": "https://github.com/example/onboarding_demo"},
        headers=owner_headers,
    ).json()["id"]

    # Requires analyzed repository
    assert (
        client.get(
            f"/api/repositories/{repo_id}/onboarding",
            headers=owner_headers,
        ).status_code
        == 400
    )

    assert (
        client.post(
            f"/api/repositories/{repo_id}/analyze",
            headers=owner_headers,
        ).status_code
        == 202
    )

    bp_res = client.get(
        f"/api/repositories/{repo_id}/onboarding",
        headers=owner_headers,
    )
    assert bp_res.status_code == 200
    bp = bp_res.json()
    assert "FastAPI" in bp["detected_stack"]
    assert bp["entry_points"][0]["path"] == "app/main.py"
    assert bp["env_vars"] == [
        {"name": "SERVICE_API_KEY", "locations": ["app/main.py:5"]}
    ]
    assert "super-secret-literal" not in bp_res.text
    assert [step["path"] for step in bp["reading_path"]] == [
        "app/main.py",
        "app/service.py",
        "tests/test_main.py",
    ]

    monkeypatch.setattr(
        "app.services.onboarding_service.generate_structured_json",
        lambda system_prompt, user_prompt, response_schema: LLMOnboardingOutput(
            overview="Requests enter via FastAPI in app/main.py and delegate to run_task().",
            execution_flow_steps=[
                LLMExecutionFlowStep(
                    title="Handle request",
                    description="endpoint delegates work to run_task.",
                    file_path="app/main.py",
                    symbol_name="endpoint",
                ),
                LLMExecutionFlowStep(
                    title="Hallucinated file",
                    description="Must be dropped.",
                    file_path="app/missing.py",
                ),
            ],
            run_and_config_notes=["Set SERVICE_API_KEY before starting uvicorn."],
            citations=[
                LLMOnboardingCitation(
                    file_path="app/main.py",
                    start_line=6,
                    end_line=8,
                    reason="FastAPI initialization and endpoint",
                ),
                LLMOnboardingCitation(
                    file_path="app/main.py",
                    start_line=1,
                    end_line=999,
                    reason="Invalid range dropped",
                ),
            ],
        ),
    )

    guide_res = client.post(
        f"/api/repositories/{repo_id}/onboarding/guide",
        headers=owner_headers,
    )
    assert guide_res.status_code == 200
    guide = guide_res.json()
    assert "FastAPI" in guide["overview"]
    assert [s["file_path"] for s in guide["execution_flow_steps"]] == ["app/main.py"]
    assert len(guide["citations"]) == 1
    assert guide["citations"][0]["start_line"] == 6

    # Ownership enforcement
    assert (
        client.get(
            f"/api/repositories/{repo_id}/onboarding",
            headers=other_headers,
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/repositories/{repo_id}/onboarding/guide",
            headers=other_headers,
        ).status_code
        == 404
    )
