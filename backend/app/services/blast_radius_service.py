import posixpath
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

from app.services.coverage_service import extract_test_target_stem, is_test_file


@dataclass(frozen=True)
class BlastRadiusFileInput:
    """Lightweight file metadata used for dependency blast-radius calculation."""

    file_id: str
    path: str
    language: str
    loc: int
    hotspot_score: float


@dataclass(frozen=True)
class ImpactedFileResult:
    """A downstream file impacted directly or transitively by a code change."""

    file_id: str
    path: str
    language: str
    hotspot_score: float
    hop_distance: int
    via_path: str


@dataclass(frozen=True)
class BlastRadiusReport:
    """Complete reverse-dependency impact summary for a set of changed file paths."""

    changed_files: list[str]
    unmatched_paths: list[str]
    direct_impacted: list[ImpactedFileResult]
    transitive_impacted: list[ImpactedFileResult]
    impacted_tests: list[str]
    affected_hotspots: list[ImpactedFileResult]
    total_impacted_files: int
    risk_level: str
    risk_reasons: list[str]


def _normalize_path(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def _file_stem(path: str) -> str:
    filename = posixpath.basename(_normalize_path(path)).lower()
    stem, _ext = posixpath.splitext(filename)
    return stem


def _assess_risk(
    changed_items: Sequence[BlastRadiusFileInput],
    impacted_items: Sequence[ImpactedFileResult],
    impacted_tests: Sequence[str],
) -> tuple[str, list[str]]:
    reasons: list[str] = []
    max_hotspot = max(
        [item.hotspot_score for item in changed_items]
        + [item.hotspot_score for item in impacted_items],
        default=0.0,
    )
    total_impacted = len(impacted_items)

    if total_impacted > 0:
        reasons.append(f"Impacts {total_impacted} downstream dependent file(s)")
    else:
        reasons.append("No downstream dependents detected in dependency graph")

    if max_hotspot >= 60.0:
        reasons.append(f"Touches high-risk hotspot (score {max_hotspot})")
    elif max_hotspot >= 25.0:
        reasons.append(f"Touches moderate hotspot (score {max_hotspot})")

    if changed_items and not impacted_tests:
        reasons.append("No matching test files detected for changed/impacted modules")
    elif impacted_tests:
        reasons.append(f"{len(impacted_tests)} relevant test file(s) should be re-run")

    if total_impacted >= 5 or max_hotspot >= 60.0:
        return "high", reasons
    if total_impacted >= 2 or max_hotspot >= 25.0 or (changed_items and not impacted_tests):
        return "medium", reasons
    return "low", reasons


def compute_blast_radius(
    changed_paths: Sequence[str],
    files: Sequence[BlastRadiusFileInput],
    dependency_edges: Sequence[tuple[str, str]],
) -> BlastRadiusReport:
    """Run BFS over reverse dependency edges to find all files impacted by a change."""
    files_by_path = {_normalize_path(item.path): item for item in files}

    # Reverse graph: target_path -> sorted list of caller_paths that import target_path
    reverse_adj: dict[str, list[str]] = {path: [] for path in files_by_path}
    for src_path, tgt_path in dependency_edges:
        norm_src = _normalize_path(src_path)
        norm_tgt = _normalize_path(tgt_path)
        if norm_src in files_by_path and norm_tgt in files_by_path and norm_src != norm_tgt:
            reverse_adj[norm_tgt].append(norm_src)

    for tgt in reverse_adj:
        reverse_adj[tgt] = sorted(set(reverse_adj[tgt]))

    matched_changed: list[BlastRadiusFileInput] = []
    unmatched_paths: list[str] = []
    seen_changed: set[str] = set()

    for raw_path in changed_paths:
        norm = _normalize_path(raw_path)
        if not norm:
            continue
        found = files_by_path.get(norm)
        if found is None:
            if norm not in unmatched_paths:
                unmatched_paths.append(norm)
            continue
        if found.path not in seen_changed:
            seen_changed.add(found.path)
            matched_changed.append(found)

    # Multi-source BFS starting from all changed files (distance 0)
    queue: deque[tuple[str, int]] = deque()
    visited: set[str] = set()
    for item in matched_changed:
        norm = _normalize_path(item.path)
        visited.add(norm)
        queue.append((norm, 0))

    direct: list[ImpactedFileResult] = []
    transitive: list[ImpactedFileResult] = []

    while queue:
        current_path, distance = queue.popleft()
        for caller_path in reverse_adj.get(current_path, []):
            if caller_path in visited:
                continue
            visited.add(caller_path)
            caller_meta = files_by_path[caller_path]
            next_dist = distance + 1
            result = ImpactedFileResult(
                file_id=caller_meta.file_id,
                path=caller_meta.path,
                language=caller_meta.language,
                hotspot_score=caller_meta.hotspot_score,
                hop_distance=next_dist,
                via_path=current_path,
            )
            if next_dist == 1:
                direct.append(result)
            else:
                transitive.append(result)
            queue.append((caller_path, next_dist))

    direct.sort(key=lambda item: (-item.hotspot_score, item.path))
    transitive.sort(key=lambda item: (item.hop_distance, -item.hotspot_score, item.path))
    all_impacted = direct + transitive

    # Collect impacted test files from BFS hits + stem matches against changed/impacted files
    touched_stems = {
        _file_stem(item.path) for item in matched_changed
    } | {_file_stem(item.path) for item in all_impacted}

    impacted_tests_set: set[str] = set()
    for item in files:
        if not is_test_file(item.path):
            continue
        norm = _normalize_path(item.path)
        if norm in visited or extract_test_target_stem(item.path) in touched_stems:
            impacted_tests_set.add(item.path)

    affected_hotspots = sorted(
        [
            ImpactedFileResult(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                hotspot_score=item.hotspot_score,
                hop_distance=0,
                via_path="(changed)",
            )
            for item in matched_changed
        ]
        + all_impacted,
        key=lambda item: (-item.hotspot_score, item.hop_distance, item.path),
    )[:8]

    impacted_tests = sorted(impacted_tests_set)
    risk_level, risk_reasons = _assess_risk(matched_changed, all_impacted, impacted_tests)

    return BlastRadiusReport(
        changed_files=sorted(item.path for item in matched_changed),
        unmatched_paths=sorted(unmatched_paths),
        direct_impacted=direct,
        transitive_impacted=transitive,
        impacted_tests=impacted_tests,
        affected_hotspots=affected_hotspots,
        total_impacted_files=len(all_impacted),
        risk_level=risk_level,
        risk_reasons=risk_reasons,
    )
