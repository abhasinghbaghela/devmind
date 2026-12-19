from app.services.test_gen_service import (
    LLMGeneratedTestCase,
    LLMTestGenOutput,
    build_testability_context,
    extract_branch_points,
    generate_unit_test_candidates,
    suggest_test_file_path,
    validate_generated_test_syntax,
)


def test_extract_branch_points_and_testability_context() -> None:
    """Extracts decision branches and dependency mock targets from Python/TS code."""
    source = (
        "def discount(price, vip):\n"
        "    if price <= 0:\n"
        "        raise ValueError('bad price')\n"
        "    elif vip:\n"
        "        return price * 0.8\n"
        "    return price\n"
    )
    ctx = build_testability_context(
        file_path="app/pricing.py",
        language="python",
        content=source,
        callees=["app/db.py"],
        call_edges=[("discount", "app/db.py", "load_rate", 4)],
    )

    assert ctx.framework == "pytest"
    assert ctx.suggested_test_path == "tests/unit/test_pricing.py"
    assert [(b.line_number, b.branch_type) for b in ctx.branch_points] == [
        (2, "if_statement"),
        (4, "elif_clause"),
    ]
    assert ctx.mock_targets == ["app/db.py", "app/db.py::load_rate"]
    assert suggest_test_file_path("src/utils/format.ts", "typescript") == "src/utils/format.test.ts"


def test_validate_generated_test_syntax_catches_invalid_python_and_ts() -> None:
    """Validates Python via ast.parse and TS/JS via Tree-sitter without executing code."""
    ok_py, err_py = validate_generated_test_syntax("def test_ok():\n    assert 1 == 1\n", "python")
    assert ok_py is True
    assert err_py is None

    bad_py, err_bad_py = validate_generated_test_syntax("def test_broken(:\n    pass\n", "python")
    assert bad_py is False
    assert "syntax check failed" in (err_bad_py or "").lower()

    ok_ts, _ = validate_generated_test_syntax("it('works', () => { expect(1).toBe(1) })", "typescript")
    assert ok_ts is True

    bad_ts, err_bad_ts = validate_generated_test_syntax("it('broken', () => { ", "typescript")
    assert bad_ts is False
    assert "parse errors" in (err_bad_ts or "").lower()


def test_generate_unit_test_candidates_validates_syntax_and_line_bounds(monkeypatch) -> None:
    """Builds grounded prompt, drops out-of-range branch lines, and verifies syntax."""
    source = (
        "def clamp(val):\n"
        "    if val < 0:\n"
        "        return 0\n"
        "    return val\n"
    )

    def fake_structured(system_prompt: str, user_prompt: str, response_schema):
        assert "L2 (if_statement): if val < 0:" in user_prompt
        return LLMTestGenOutput(
            summary="Covers negative clamping and pass-through inputs.",
            framework="pytest",
            test_cases=[
                LLMGeneratedTestCase(
                    name="test_clamp_negative",
                    category="boundary",
                    description="Clamps negative numbers to 0.",
                    covered_branch_line=2,
                ),
                LLMGeneratedTestCase(
                    name="test_bad_line",
                    category="edge",
                    description="Line out of range gets cleared.",
                    covered_branch_line=999,
                ),
            ],
            mock_targets=["app/settings.py"],
            test_code="def test_clamp_negative():\n    assert 0 == 0\n",
        )

    monkeypatch.setattr("app.services.test_gen_service.generate_structured_json", fake_structured)

    result = generate_unit_test_candidates(
        file_path="app/math_utils.py",
        language="python",
        loc=4,
        content=source,
        symbols=[("clamp", "function", 1, 4)],
        callees=[],
        call_edges=[],
        target_symbol=("clamp", 1, 4),
    )

    assert result.framework == "pytest"
    assert result.syntax_valid is True
    assert result.test_cases[0].covered_branch_line == 2
    assert result.test_cases[1].covered_branch_line is None
    assert "app/settings.py" in result.mock_targets
    assert len(extract_branch_points(source, "python")) == 1
