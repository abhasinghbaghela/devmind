from app.services.blast_radius_service import (
    BlastRadiusFileInput,
    compute_blast_radius,
)
from app.services.pr_risk_service import (
    IndexedSymbolRef,
    PRChangedFileMetricInput,
    PRRiskFileInput,
    compute_pr_risk_report,
    extract_diff_hunks,
    match_touched_symbols,
)


def test_extract_diff_hunks_and_match_touched_symbols() -> None:
    """Identifies functions overlapping unified diff @@ line intervals or context trailers."""
    patch = (
        "@@ -4,3 +4,4 @@ def verify_token(token):\n"
        " def verify_token(token):\n"
        "-    return token == 'a'\n"
        "+    return token == 'b'\n"
        "@@ -20 +21,2 @@\n"
        "+helper()\n"
    )
    symbols = [
        IndexedSymbolRef(name="verify_token", symbol_type="function", start_line=1, end_line=8),
        IndexedSymbolRef(name="unused_fn", symbol_type="function", start_line=10, end_line=15),
        IndexedSymbolRef(name="helper", symbol_type="function", start_line=19, end_line=24),
    ]

    hunks = extract_diff_hunks(patch)
    assert len(hunks) == 2
    assert hunks[0].old_start == 4
    assert hunks[0].old_end == 6
    assert hunks[1].old_start == 20
    assert hunks[1].old_end == 20

    touched = match_touched_symbols(patch, symbols)
    assert touched == ["verify_token", "helper"]


def test_compute_pr_risk_report_scores_factors_and_missing_tests() -> None:
    """Combines complexity, centrality, coverage gaps, and churn transparently."""
    repo_files = [
        PRRiskFileInput(
            file_id="f1",
            path="app/auth.py",
            language="python",
            loc=120,
            branch_count=14,
            in_degree=4,
            out_degree=1,
            hotspot_score=72.0,
            symbols=[
                IndexedSymbolRef(
                    name="authenticate",
                    symbol_type="function",
                    start_line=10,
                    end_line=35,
                )
            ],
        ),
        PRRiskFileInput(
            file_id="f2",
            path="app/routes.py",
            language="python",
            loc=40,
            branch_count=3,
            in_degree=1,
            out_degree=1,
            hotspot_score=20.0,
        ),
        PRRiskFileInput(
            file_id="f3",
            path="tests/test_routes.py",
            language="python",
            loc=20,
            branch_count=1,
            in_degree=0,
            out_degree=1,
            hotspot_score=5.0,
        ),
    ]
    edges = [
        ("app/routes.py", "app/auth.py"),
        ("tests/test_routes.py", "app/routes.py"),
    ]
    blast_radius = compute_blast_radius(
        changed_paths=["app/auth.py"],
        files=[
            BlastRadiusFileInput(
                file_id=f.file_id,
                path=f.path,
                language=f.language,
                loc=f.loc,
                hotspot_score=f.hotspot_score,
            )
            for f in repo_files
        ],
        dependency_edges=edges,
    )

    report = compute_pr_risk_report(
        changed_files=[
            PRChangedFileMetricInput(
                filename="app/auth.py",
                status="modified",
                additions=65,
                deletions=30,
                patch="@@ -12,4 +12,6 @@\n+    if not token:\n+        return False\n",
            )
        ],
        repo_files=repo_files,
        dependency_edges=edges,
        blast_radius=blast_radius,
    )

    assert len(report.factors) == 4
    expected_total = round(sum(f.score for f in report.factors), 1)
    assert report.risk_score == expected_total
    assert report.risk_level in {"medium", "high"}
    assert "triage" in report.methodology_note.lower()
    assert report.touched_symbols_by_file == {"app/auth.py": ["authenticate"]}
    assert report.missing_test_coverage_files == ["app/auth.py"]
    assert any(item.action == "re_run" and item.target_path == "tests/test_routes.py" for item in report.recommended_tests)
    assert any(item.action == "add_test" and item.target_path == "tests/unit/test_auth.py" for item in report.recommended_tests)


def test_compute_pr_risk_report_credits_tests_updated_in_same_pr() -> None:
    """Marks a changed source file as tested when its test file is updated in the same PR."""
    repo_files = [
        PRRiskFileInput(
            file_id="f1",
            path="app/billing.py",
            language="python",
            loc=20,
            branch_count=2,
            in_degree=0,
            out_degree=0,
            hotspot_score=10.0,
        ),
    ]
    blast_radius = compute_blast_radius(
        changed_paths=["app/billing.py", "tests/test_billing.py"],
        files=[
            BlastRadiusFileInput(
                file_id="f1",
                path="app/billing.py",
                language="python",
                loc=20,
                hotspot_score=10.0,
            )
        ],
        dependency_edges=[],
    )

    report = compute_pr_risk_report(
        changed_files=[
            PRChangedFileMetricInput(
                filename="app/billing.py",
                status="modified",
                additions=5,
                deletions=2,
                patch="@@ -1,2 +1,3 @@",
            ),
            PRChangedFileMetricInput(
                filename="tests/test_billing.py",
                status="added",
                additions=15,
                deletions=0,
                patch="@@ -0,0 +1,15 @@",
            ),
        ],
        repo_files=repo_files,
        dependency_edges=[],
        blast_radius=blast_radius,
    )

    assert report.missing_test_coverage_files == []
    assert report.risk_level == "low"
    coverage_factor = next(f for f in report.factors if f.key == "coverage_gap")
    assert coverage_factor.score == 0.0
