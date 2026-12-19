from app.services.onboarding_service import (
    LLMExecutionFlowStep,
    LLMOnboardingCitation,
    LLMOnboardingOutput,
    OnboardingFileInput,
    OnboardingSymbolRef,
    build_onboarding_blueprint,
    detect_entry_points,
    extract_env_var_references,
    verify_onboarding_walkthrough,
)


def test_detect_entry_points_and_extract_env_vars_without_values() -> None:
    """Finds entry points and environment variable NAMES only (never secrets/values)."""
    files = [
        OnboardingFileInput(
            file_id="f1",
            path="backend/app/main.py",
            language="python",
            loc=12,
            branch_count=1,
            in_degree=0,
            out_degree=2,
            hotspot_score=15.0,
            content=(
                "import os\n"
                "from fastapi import FastAPI\n"
                "SECRET = os.getenv('JWT_SECRET_KEY', 'fallback_do_not_leak')\n"
                "app = FastAPI()\n"
            ),
            symbols=[OnboardingSymbolRef("health", "function", 5, 10)],
        ),
        OnboardingFileInput(
            file_id="f2",
            path="frontend/src/main.tsx",
            language="tsx",
            loc=6,
            branch_count=0,
            in_degree=0,
            out_degree=1,
            hotspot_score=8.0,
            content="const api = import.meta.env.VITE_API_URL;\ncreateRoot(root).render(<App />);\n",
        ),
        OnboardingFileInput(
            file_id="f3",
            path="tests/test_main.py",
            language="python",
            loc=4,
            branch_count=0,
            in_degree=0,
            out_degree=1,
            hotspot_score=2.0,
            content="os.getenv('TEST_ONLY_SECRET')\n",
        ),
    ]

    entries = detect_entry_points(files)
    assert [e.path for e in entries] == ["backend/app/main.py", "frontend/src/main.tsx"]
    assert "FastAPI" in entries[0].reason

    env_vars = extract_env_var_references(files)
    assert [v.name for v in env_vars] == ["JWT_SECRET_KEY", "VITE_API_URL"]
    assert env_vars[0].locations == ["backend/app/main.py:3"]
    assert "fallback_do_not_leak" not in str(env_vars)


def test_build_onboarding_blueprint_orders_reading_path_and_setup() -> None:
    """Builds a layered reading path from entry points -> core modules -> tests."""
    files = [
        OnboardingFileInput(
            file_id="f-main",
            path="app/main.py",
            language="python",
            loc=15,
            branch_count=1,
            in_degree=0,
            out_degree=1,
            hotspot_score=10.0,
            content="from app.core import engine\napp = FastAPI()\n",
        ),
        OnboardingFileInput(
            file_id="f-core",
            path="app/core.py",
            language="python",
            loc=50,
            branch_count=6,
            in_degree=2,
            out_degree=0,
            hotspot_score=45.0,
            content="def engine():\n    return True\n",
        ),
        OnboardingFileInput(
            file_id="f-test",
            path="tests/test_core.py",
            language="python",
            loc=10,
            branch_count=0,
            in_degree=0,
            out_degree=1,
            hotspot_score=2.0,
            content="from app.core import engine\n",
        ),
    ]
    edges = [
        ("app/main.py", "app/core.py"),
        ("tests/test_core.py", "app/core.py"),
    ]

    blueprint = build_onboarding_blueprint("demo/repo", files, edges)

    assert "Python" in blueprint.detected_stack
    assert "FastAPI" in blueprint.detected_stack
    assert [step.path for step in blueprint.reading_path] == [
        "app/main.py",
        "app/core.py",
        "tests/test_core.py",
    ]
    assert blueprint.reading_path[0].stage == "1. Entry Point"
    assert blueprint.reading_path[1].stage == "2. Core Module"
    assert blueprint.reading_path[2].stage == "3. Verification & Tests"
    assert any("pytest" in step for step in blueprint.setup_steps)


def test_verify_onboarding_walkthrough_drops_hallucinated_paths_and_lines() -> None:
    """Rejects citations or execution steps pointing to nonexistent files or out-of-range lines."""
    file_obj = OnboardingFileInput(
        file_id="f1",
        path="app/main.py",
        language="python",
        loc=10,
        branch_count=0,
        in_degree=0,
        out_degree=0,
        hotspot_score=5.0,
        content="\n" * 10,
    )
    raw = LLMOnboardingOutput(
        overview="FastAPI entrypoint.",
        execution_flow_steps=[
            LLMExecutionFlowStep(
                title="Boot API",
                description="Initializes routes.",
                file_path="app/main.py",
                symbol_name="create_app",
            ),
            LLMExecutionFlowStep(
                title="Fake step",
                description="Should be stripped.",
                file_path="app/fake.py",
            ),
        ],
        run_and_config_notes=["Run uvicorn app.main:app"],
        citations=[
            LLMOnboardingCitation(
                file_path="app/main.py",
                start_line=1,
                end_line=5,
                reason="Entrypoint definition",
            ),
            LLMOnboardingCitation(
                file_path="app/main.py",
                start_line=1,
                end_line=99,
                reason="Out of bounds",
            ),
        ],
    )

    verified = verify_onboarding_walkthrough(raw, {"app/main.py": file_obj})

    assert [s.file_path for s in verified.execution_flow_steps] == ["app/main.py"]
    assert len(verified.citations) == 1
    assert verified.citations[0].start_line == 1
    assert verified.citations[0].end_line == 5
