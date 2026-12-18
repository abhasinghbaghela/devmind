from app.services.coverage_service import (
    CoverageFileInput,
    compute_coverage_insights,
    extract_test_target_stem,
    is_ignored_scaffold_file,
    is_test_file,
)


def test_classifies_python_and_ts_test_files_and_ignores_scaffold() -> None:
    """Detects test files across languages while skipping package/setup scaffolds."""
    assert is_test_file("tests/unit/test_auth_service.py") is True
    assert is_test_file("frontend/src/App.test.tsx") is True
    assert is_test_file("frontend/src/api.spec.ts") is True
    assert is_test_file("internal/handler_test.go") is True
    assert is_test_file("tests/smoke.py") is True

    assert is_test_file("app/services/auth_service.py") is False
    assert is_test_file("app/__init__.py") is False
    assert is_test_file("tests/conftest.py") is False

    assert is_ignored_scaffold_file("app/__init__.py") is True
    assert is_ignored_scaffold_file("tests/conftest.py") is True
    assert is_ignored_scaffold_file("app/main.py") is False

    assert extract_test_target_stem("tests/unit/test_auth_service.py") == "auth_service"
    assert extract_test_target_stem("frontend/src/App.test.tsx") == "app"
    assert extract_test_target_stem("src/parser.spec.ts") == "parser"


def test_matches_via_direct_import_and_filename_stem_and_ranks_untested() -> None:
    """Matches tests by edge or filename and ranks untested files by hotspot risk."""
    files = [
        CoverageFileInput("1", "app/__init__.py", "python", 1, 0, 0, 0.0),
        CoverageFileInput("2", "tests/conftest.py", "python", 15, 0, 0, 0.0),
        CoverageFileInput("3", "app/auth.py", "python", 60, 4, 2, 42.0),
        CoverageFileInput("4", "app/search.py", "python", 80, 6, 3, 75.0),
        CoverageFileInput("5", "app/payments.py", "python", 120, 10, 4, 92.5),
        CoverageFileInput("6", "app/helpers.py", "python", 25, 1, 1, 15.0),
        CoverageFileInput("7", "tests/test_auth.py", "python", 20, 0, 0, 0.0),
        CoverageFileInput("8", "tests/integration_flow.py", "python", 30, 0, 0, 0.0),
    ]
    # integration_flow.py directly imports app/search.py; test_auth.py matches app/auth.py by stem
    edges = [
        ("tests/integration_flow.py", "app/search.py"),
    ]

    report = compute_coverage_insights(files, edges)

    assert report.total_source_files == 4
    assert report.total_test_files == 2
    assert report.tested_source_files == 2
    assert report.untested_source_files == 2
    assert report.coverage_ratio_pct == 50.0
    assert report.test_files == ["tests/integration_flow.py", "tests/test_auth.py"]

    covered_paths = [item.path for item in report.covered_files]
    assert covered_paths == ["app/search.py", "app/auth.py"]
    assert report.covered_files[0].match_reasons == ["Direct import from test file"]
    assert report.covered_files[1].match_reasons == ["Matching test filename"]

    # Highest-risk untested file comes first
    untested_paths = [item.path for item in report.untested_hotspots]
    assert untested_paths == ["app/payments.py", "app/helpers.py"]
    assert report.untested_hotspots[0].hotspot_score == 92.5
