import posixpath
from collections.abc import Sequence
from dataclasses import dataclass

from app.services.dependency_graph import explain_hotspot

_TEST_DIR_SEGMENTS = frozenset({"test", "tests", "__tests__", "spec", "specs"})
_TEST_SUPPORT_FILENAMES = frozenset({
    "conftest.py",
    "setuptests.ts",
    "setuptests.tsx",
    "setuptests.js",
    "setuptests.jsx",
    "vitest.setup.ts",
    "vitest.setup.js",
    "jest.setup.ts",
    "jest.setup.js",
})


@dataclass(frozen=True)
class CoverageFileInput:
    """Lightweight file metadata needed to compute static test coverage insights."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    hotspot_score: float


@dataclass(frozen=True)
class CoveredFileResult:
    """A production source file matched to one or more test files."""

    file_id: str
    path: str
    language: str
    loc: int
    hotspot_score: float
    matched_tests: list[str]
    match_reasons: list[str]


@dataclass(frozen=True)
class UntestedHotspotResult:
    """A production source file with no detected test coverage, ranked by risk."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    hotspot_score: float
    reasons: list[str]


@dataclass(frozen=True)
class CoverageReport:
    """Repository-wide static test coverage summary and untested hotspots."""

    total_source_files: int
    total_test_files: int
    tested_source_files: int
    untested_source_files: int
    coverage_ratio_pct: float
    test_files: list[str]
    covered_files: list[CoveredFileResult]
    untested_hotspots: list[UntestedHotspotResult]


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def is_ignored_scaffold_file(path: str) -> bool:
    """Return True for package markers and test harness config files (e.g., __init__.py, conftest.py)."""
    filename = posixpath.basename(_normalize_path(path)).lower()
    return filename == "__init__.py" or filename in _TEST_SUPPORT_FILENAMES


def is_test_file(path: str) -> bool:
    """Classify whether a repository path represents an automated test file."""
    normalized = _normalize_path(path).lower()
    parts = [part for part in normalized.split("/") if part]
    if not parts:
        return False

    filename = parts[-1]
    if is_ignored_scaffold_file(normalized):
        return False

    stem, _ext = posixpath.splitext(filename)
    if filename.startswith("test_") or stem.endswith("_test"):
        return True
    if ".test." in filename or ".spec." in filename:
        return True

    parent_dirs = set(parts[:-1])
    return bool(parent_dirs & _TEST_DIR_SEGMENTS)


def extract_test_target_stem(path: str) -> str:
    """Derive the probable source module stem from a test filename."""
    filename = posixpath.basename(_normalize_path(path)).lower()
    stem, _ext = posixpath.splitext(filename)

    if stem.endswith(".test"):
        stem = stem[: -len(".test")]
    elif stem.endswith(".spec"):
        stem = stem[: -len(".spec")]

    if stem.startswith("test_"):
        stem = stem[len("test_") :]
    elif stem.endswith("_test"):
        stem = stem[: -len("_test")]

    return stem


def _source_stem(path: str) -> str:
    filename = posixpath.basename(_normalize_path(path)).lower()
    stem, _ext = posixpath.splitext(filename)
    return stem


def compute_coverage_insights(
    files: Sequence[CoverageFileInput],
    dependency_edges: Sequence[tuple[str, str]],
) -> CoverageReport:
    """Identify test files, match them to source files, and rank untested hotspots."""
    test_files: list[CoverageFileInput] = []
    source_files: list[CoverageFileInput] = []

    for item in files:
        if is_test_file(item.path):
            test_files.append(item)
        elif not is_ignored_scaffold_file(item.path):
            source_files.append(item)

    test_paths = {item.path for item in test_files}
    source_by_path = {item.path: item for item in source_files}

    # Map source path -> {test_path: set of reasons}
    matches: dict[str, dict[str, set[str]]] = {item.path: {} for item in source_files}

    # Signal 1: Direct internal import from a test file to a source file
    for src_path, tgt_path in dependency_edges:
        if src_path in test_paths and tgt_path in source_by_path:
            matches[tgt_path].setdefault(src_path, set()).add(
                "Direct import from test file"
            )

    # Signal 2: Matching filename convention (e.g., test_auth_service.py -> auth_service.py)
    source_by_stem: dict[str, list[str]] = {}
    for src_item in source_files:
        stem = _source_stem(src_item.path)
        if stem:
            source_by_stem.setdefault(stem, []).append(src_item.path)

    for test_item in test_files:
        target_stem = extract_test_target_stem(test_item.path)
        if not target_stem:
            continue
        for matched_source_path in source_by_stem.get(target_stem, []):
            matches[matched_source_path].setdefault(test_item.path, set()).add(
                "Matching test filename"
            )

    covered: list[CoveredFileResult] = []
    untested: list[UntestedHotspotResult] = []

    for src_item in source_files:
        matched_map = matches[src_item.path]
        if matched_map:
            all_reasons = sorted(
                {reason for reasons in matched_map.values() for reason in reasons}
            )
            covered.append(
                CoveredFileResult(
                    file_id=src_item.file_id,
                    path=src_item.path,
                    language=src_item.language,
                    loc=src_item.loc,
                    hotspot_score=src_item.hotspot_score,
                    matched_tests=sorted(matched_map.keys()),
                    match_reasons=all_reasons,
                )
            )
        else:
            reasons = explain_hotspot(
                src_item.in_degree,
                src_item.branch_count,
                src_item.loc,
            )
            untested.append(
                UntestedHotspotResult(
                    file_id=src_item.file_id,
                    path=src_item.path,
                    language=src_item.language,
                    loc=src_item.loc,
                    branch_count=src_item.branch_count,
                    in_degree=src_item.in_degree,
                    hotspot_score=src_item.hotspot_score,
                    reasons=reasons,
                )
            )

    covered.sort(key=lambda item: (-item.hotspot_score, item.path))
    untested.sort(key=lambda item: (-item.hotspot_score, -item.loc, item.path))

    total_sources = len(source_files)
    tested_count = len(covered)
    untested_count = len(untested)
    ratio = round((tested_count / total_sources) * 100.0, 1) if total_sources else 0.0

    return CoverageReport(
        total_source_files=total_sources,
        total_test_files=len(test_files),
        tested_source_files=tested_count,
        untested_source_files=untested_count,
        coverage_ratio_pct=ratio,
        test_files=sorted(test_paths),
        covered_files=covered,
        untested_hotspots=untested,
    )
