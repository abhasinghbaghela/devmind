import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.core.path_utils import normalize_repo_path
from app.services.blast_radius_service import BlastRadiusReport
from app.services.coverage_service import (
    CoverageFileInput,
    CoverageReport,
    compute_coverage_insights,
    extract_test_target_stem,
    is_ignored_scaffold_file,
    is_test_file,
)

_HUNK_HEADER_RE = re.compile(r"^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(.*)$")


@dataclass(frozen=True)
class DiffHunkRange:
    """Line intervals extracted from a unified diff @@ hunk header."""

    old_start: int
    old_end: int
    new_start: int
    new_end: int
    header_context: str


@dataclass(frozen=True)
class IndexedSymbolRef:
    """Minimal symbol coordinates used to match diff hunks to AST symbols."""

    name: str
    symbol_type: str
    start_line: int
    end_line: int


@dataclass(frozen=True)
class PRRiskFileInput:
    """Per-file repository metrics combined with indexed symbols for PR risk scoring."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    out_degree: int
    hotspot_score: float
    symbols: Sequence[IndexedSymbolRef] = ()


@dataclass(frozen=True)
class PRChangedFileMetricInput:
    """Normalized PR diff metrics for a single changed file."""

    filename: str
    status: str
    additions: int
    deletions: int
    patch: str | None


@dataclass(frozen=True)
class PRRiskFactor:
    """Single transparent scoring component contributing to overall PR risk."""

    key: str
    label: str
    score: float
    max_score: float
    summary: str


@dataclass(frozen=True)
class RiskyModificationItem:
    """Specific changed file highlighted with touched AST symbols and risk flags."""

    file_path: str
    touched_symbols: list[str]
    additions: int
    deletions: int
    hotspot_score: float
    in_degree: int
    is_tested: bool
    flags: list[str]


@dataclass(frozen=True)
class RecommendedTestItem:
    """Actionable test run or new test candidate recommended for a PR."""

    target_path: str
    action: str
    reason: str


@dataclass(frozen=True)
class PRRiskReport:
    """Transparent heuristic PR risk intelligence scorecard."""

    risk_score: float
    risk_level: str
    methodology_note: str
    factors: list[PRRiskFactor]
    touched_symbols_by_file: dict[str, list[str]]
    missing_test_coverage_files: list[str]
    risky_modifications: list[RiskyModificationItem]
    recommended_tests: list[RecommendedTestItem]


def extract_diff_hunks(patch: str | None) -> list[DiffHunkRange]:
    """Parse unified diff @@ hunk headers into old/new line intervals."""
    if not patch:
        return []
    hunks: list[DiffHunkRange] = []
    for raw_line in patch.splitlines():
        match = _HUNK_HEADER_RE.match(raw_line)
        if not match:
            continue
        old_start = int(match.group(1))
        old_count = int(match.group(2)) if match.group(2) is not None else 1
        new_start = int(match.group(3))
        new_count = int(match.group(4)) if match.group(4) is not None else 1
        header_context = match.group(5).strip()
        hunks.append(
            DiffHunkRange(
                old_start=old_start,
                old_end=old_start + max(old_count - 1, 0),
                new_start=new_start,
                new_end=new_start + max(new_count - 1, 0),
                header_context=header_context,
            )
        )
    return hunks


def match_touched_symbols(
    patch: str | None,
    symbols: Sequence[IndexedSymbolRef],
) -> list[str]:
    """Identify indexed AST symbols whose line ranges intersect unified diff hunks."""
    if not patch or not symbols:
        return []

    hunks = extract_diff_hunks(patch)
    if not hunks:
        return []

    matched: list[str] = []
    seen: set[str] = set()
    for sym in symbols:
        if sym.symbol_type == "module":
            continue
        overlaps = any(
            (sym.start_line <= hunk.old_end and sym.end_line >= hunk.old_start)
            or (sym.start_line <= hunk.new_end and sym.end_line >= hunk.new_start)
            for hunk in hunks
        )
        # Also honor git's @@ context trailer when a change occurs inside a multi-line body
        if not overlaps:
            overlaps = any(sym.name and sym.name in hunk.header_context for hunk in hunks)

        if overlaps and sym.name not in seen:
            seen.add(sym.name)
            matched.append(sym.name)

    return matched


def _suggest_test_path(source_path: str, language: str) -> str:
    norm = normalize_repo_path(source_path)
    parts = norm.split("/")
    filename = parts[-1]
    stem, ext = filename.rsplit(".", 1) if "." in filename else (filename, "")

    if language == "python" or ext == "py":
        return f"tests/unit/test_{stem}.py"
    if ext in {"ts", "tsx", "js", "jsx"}:
        parent = "/".join(parts[:-1])
        prefix = f"{parent}/" if parent else ""
        return f"{prefix}{stem}.test.{ext}"
    return f"tests/test_{stem}"


def compute_pr_risk_report(
    changed_files: Sequence[PRChangedFileMetricInput],
    repo_files: Sequence[PRRiskFileInput],
    dependency_edges: Sequence[tuple[str, str]],
    blast_radius: BlastRadiusReport,
) -> PRRiskReport:
    """Calculate a transparent, auditable multi-factor risk scorecard for a PR."""
    files_by_path = {normalize_repo_path(item.path): item for item in repo_files}

    coverage_report: CoverageReport = compute_coverage_insights(
        [
            CoverageFileInput(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                branch_count=item.branch_count,
                in_degree=item.in_degree,
                hotspot_score=item.hotspot_score,
            )
            for item in repo_files
        ],
        dependency_edges,
    )
    covered_map = {
        normalize_repo_path(entry.path): entry.matched_tests
        for entry in coverage_report.covered_files
    }

    touched_symbols_by_file: dict[str, list[str]] = {}
    changed_source_files: list[tuple[PRChangedFileMetricInput, PRRiskFileInput | None]] = []
    pr_test_files: list[str] = []

    total_churn = 0
    for cf in changed_files:
        norm_path = normalize_repo_path(cf.filename)
        total_churn += max(cf.additions, 0) + max(cf.deletions, 0)
        repo_meta = files_by_path.get(norm_path)
        if repo_meta is not None:
            touched = match_touched_symbols(cf.patch, repo_meta.symbols)
            if touched:
                touched_symbols_by_file[norm_path] = touched

        if is_test_file(norm_path):
            pr_test_files.append(norm_path)
        elif not is_ignored_scaffold_file(norm_path):
            changed_source_files.append((cf, repo_meta))

    # Factor 1: Complexity & Hotspot Exposure (0 - 25 pts)
    max_hotspot = max(
        (meta.hotspot_score for _cf, meta in changed_source_files if meta is not None),
        default=0.0,
    )
    max_branches = max(
        (meta.branch_count for _cf, meta in changed_source_files if meta is not None),
        default=0,
    )
    complexity_score = round(min(25.0, max_hotspot * 0.22 + min(max_branches, 25) * 0.35), 1)
    complexity_factor = PRRiskFactor(
        key="complexity",
        label="Complexity & Hotspot Exposure",
        score=complexity_score,
        max_score=25.0,
        summary=(
            f"Peak changed hotspot score {max_hotspot:.1f}/100 and up to {max_branches} AST branches"
            if changed_source_files
            else "Only non-source or test files modified"
        ),
    )

    # Factor 2: Dependency Centrality & Blast Radius (0 - 30 pts)
    max_in_degree = max(
        (meta.in_degree for _cf, meta in changed_source_files if meta is not None),
        default=0,
    )
    impacted_count = blast_radius.total_impacted_files
    centrality_score = round(min(30.0, max_in_degree * 3.0 + impacted_count * 2.5), 1)
    centrality_factor = PRRiskFactor(
        key="centrality",
        label="Dependency Centrality & Blast Radius",
        score=centrality_score,
        max_score=30.0,
        summary=(
            f"Max fan-in {max_in_degree} importer(s); {impacted_count} downstream file(s) in blast radius"
        ),
    )

    # Factor 3: Test Coverage Gap (0 - 25 pts)
    missing_coverage_files: list[str] = []
    risky_modifications: list[RiskyModificationItem] = []

    for cf, meta in changed_source_files:
        norm_path = normalize_repo_path(cf.filename)
        matched_tests = covered_map.get(norm_path, [])
        # Also credit test files modified within the same PR whose stem matches this file
        stem = norm_path.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
        pr_matching_tests = [t for t in pr_test_files if extract_test_target_stem(t) == stem]
        is_tested = bool(matched_tests or pr_matching_tests)
        if not is_tested:
            missing_coverage_files.append(norm_path)

        hotspot = meta.hotspot_score if meta is not None else 0.0
        in_degree = meta.in_degree if meta is not None else 0
        branches = meta.branch_count if meta is not None else 0
        churn = cf.additions + cf.deletions

        flags: list[str] = []
        if not is_tested:
            flags.append("No matching automated tests detected")
        if hotspot >= 50.0:
            flags.append(f"High hotspot score ({hotspot:.1f})")
        if in_degree >= 3:
            flags.append(f"High fan-in ({in_degree} importers)")
        if branches >= 10:
            flags.append(f"High branching complexity ({branches} branches)")
        if churn >= 80:
            flags.append(f"Large diff churn ({churn} lines)")

        if flags or touched_symbols_by_file.get(norm_path):
            risky_modifications.append(
                RiskyModificationItem(
                    file_path=norm_path,
                    touched_symbols=touched_symbols_by_file.get(norm_path, []),
                    additions=cf.additions,
                    deletions=cf.deletions,
                    hotspot_score=hotspot,
                    in_degree=in_degree,
                    is_tested=is_tested,
                    flags=flags,
                )
            )

    if changed_source_files:
        untested_ratio = len(missing_coverage_files) / len(changed_source_files)
        raw_cov_score = untested_ratio * 22.0
        if not pr_test_files:
            raw_cov_score += 3.0
        coverage_score = round(min(25.0, raw_cov_score), 1)
        coverage_summary = (
            f"{len(missing_coverage_files)}/{len(changed_source_files)} changed source file(s) lack detected tests"
            + ("; PR includes no test file updates" if not pr_test_files else "")
        )
    else:
        coverage_score = 0.0
        coverage_summary = "PR modifies test or scaffold files only"

    coverage_factor = PRRiskFactor(
        key="coverage_gap",
        label="Missing Test Coverage",
        score=coverage_score,
        max_score=25.0,
        summary=coverage_summary,
    )

    # Factor 4: Diff Size & Change Dispersion (0 - 20 pts)
    num_changed = len(changed_files)
    size_score = round(min(20.0, total_churn / 25.0 + num_changed * 1.5), 1)
    size_factor = PRRiskFactor(
        key="change_size",
        label="Diff Churn & File Dispersion",
        score=size_score,
        max_score=20.0,
        summary=f"{total_churn} added/deleted line(s) across {num_changed} file(s)",
    )

    factors = [complexity_factor, centrality_factor, coverage_factor, size_factor]
    risk_score = round(min(100.0, sum(f.score for f in factors)), 1)
    if risk_score >= 65.0:
        risk_level = "high"
    elif risk_score >= 30.0:
        risk_level = "medium"
    else:
        risk_level = "low"

    # Sort risky modifications by untested first, then hotspot score, then churn
    risky_modifications.sort(
        key=lambda item: (
            item.is_tested,
            -item.hotspot_score,
            -(item.additions + item.deletions),
            item.file_path,
        )
    )

    # Build concrete test recommendations: existing impacted tests to re-run + new test suggestions
    recommended_tests: list[RecommendedTestItem] = []
    seen_targets: set[str] = set()

    for test_path in blast_radius.impacted_tests[:6]:
        if test_path not in seen_targets:
            seen_targets.add(test_path)
            recommended_tests.append(
                RecommendedTestItem(
                    target_path=test_path,
                    action="re_run",
                    reason="Linked directly or transitively to changed files in the dependency graph",
                )
            )

    for cf, meta in changed_source_files:
        norm_path = normalize_repo_path(cf.filename)
        if norm_path not in missing_coverage_files:
            continue
        language = meta.language if meta is not None else "python"
        suggested_test = _suggest_test_path(norm_path, language)
        if suggested_test in seen_targets:
            continue
        seen_targets.add(suggested_test)
        symbols_note = (
            f" covering touched symbol(s): {', '.join(touched_symbols_by_file[norm_path])}"
            if norm_path in touched_symbols_by_file
            else ""
        )
        recommended_tests.append(
            RecommendedTestItem(
                target_path=suggested_test,
                action="add_test",
                reason=f"No automated tests detected for {norm_path}; add unit tests{symbols_note}",
            )
        )

    return PRRiskReport(
        risk_score=risk_score,
        risk_level=risk_level,
        methodology_note=(
            "Transparent deterministic heuristic combining complexity (0-25), dependency centrality & "
            "blast radius (0-30), test coverage gaps (0-25), and diff churn (0-20). Intended for triage "
            "prioritization, not as a statistically calibrated defect prediction."
        ),
        factors=factors,
        touched_symbols_by_file=touched_symbols_by_file,
        missing_test_coverage_files=sorted(missing_coverage_files),
        risky_modifications=risky_modifications,
        recommended_tests=recommended_tests,
    )
