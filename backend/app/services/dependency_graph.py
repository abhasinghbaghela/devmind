import posixpath
from collections.abc import Mapping
from dataclasses import dataclass

from app.services.ast_parser import ParsedFileAnalysis, analyze_source_file

_JS_TS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")


@dataclass(frozen=True)
class DependencyEdge:
    """Directed internal import edge between two repository file paths."""

    source_path: str
    target_path: str
    import_name: str


@dataclass(frozen=True)
class FileGraphMetrics:
    """Calculated complexity, graph centrality, and explainable hotspot score."""

    path: str
    branch_count: int
    in_degree: int
    out_degree: int
    hotspot_score: float
    reasons: list[str]


def count_branch_nodes(content: str, language: str) -> int:
    """Count AST decision/branching points as a lightweight complexity metric."""
    return analyze_source_file(content, language).branch_count


def extract_imports(content: str, language: str) -> list[str]:
    """Extract raw module/path import strings from Python or JS/TS ASTs."""
    return analyze_source_file(content, language).imports


def _resolve_python_import(
    source_path: str,
    raw_import: str,
    known_paths: set[str],
) -> str | None:
    """Resolve a Python absolute or relative import to an indexed repo file."""
    source_dir = posixpath.dirname(source_path)

    # Relative imports: '.engine', '..utils', or '.'
    if raw_import.startswith("."):
        dot_count = len(raw_import) - len(raw_import.lstrip("."))
        remainder = raw_import[dot_count:].replace(".", "/")
        base_dir = source_dir
        for _ in range(dot_count - 1):
            base_dir = posixpath.dirname(base_dir)
        prefix = posixpath.normpath(posixpath.join(base_dir, remainder)) if remainder else base_dir
        prefix = "" if prefix == "." else prefix.lstrip("./")
        candidates = (
            [f"{prefix}.py", f"{prefix}/__init__.py"]
            if prefix
            else ["__init__.py"]
        )
        for cand in candidates:
            if cand in known_paths:
                return cand
        return None

    # Absolute imports: check exact path, common src/backend roots, or unique suffix
    mod_path = raw_import.replace(".", "/")
    direct_candidates = [
        f"{mod_path}.py",
        f"{mod_path}/__init__.py",
        f"src/{mod_path}.py",
        f"src/{mod_path}/__init__.py",
        f"backend/{mod_path}.py",
        f"backend/{mod_path}/__init__.py",
    ]
    for cand in direct_candidates:
        if cand in known_paths:
            return cand

    # Trim final symbol segment in 'from pkg.mod import ClassName' if needed
    if "/" in mod_path:
        parent_mod = mod_path.rsplit("/", 1)[0]
        for cand in (f"{parent_mod}.py", f"{parent_mod}/__init__.py"):
            if cand in known_paths:
                return cand

    suffix_targets = (f"/{mod_path}.py", f"/{mod_path}/__init__.py")
    matches = [p for p in known_paths if p.endswith(suffix_targets)]
    if len(matches) == 1:
        return matches[0]

    return None


def _resolve_js_ts_import(
    source_path: str,
    raw_import: str,
    known_paths: set[str],
) -> str | None:
    """Resolve relative JS/TS imports ('./AuthForm', '../api/devmind') to repo files."""
    if not raw_import.startswith("."):
        return None

    source_dir = posixpath.dirname(source_path)
    joined = posixpath.normpath(posixpath.join(source_dir, raw_import)).lstrip("./")

    if joined in known_paths:
        return joined

    for ext in _JS_TS_EXTENSIONS:
        if f"{joined}{ext}" in known_paths:
            return f"{joined}{ext}"
        if f"{joined}/index{ext}" in known_paths:
            return f"{joined}/index{ext}"

    return None


def resolve_import_to_path(
    source_path: str,
    language: str,
    raw_import: str,
    known_paths: set[str],
) -> str | None:
    """Map a raw import statement to an internal file path, or None if external."""
    target: str | None
    if language == "python":
        target = _resolve_python_import(source_path, raw_import, known_paths)
    else:
        target = _resolve_js_ts_import(source_path, raw_import, known_paths)

    if target == source_path:
        return None
    return target


def find_cycles(nodes: list[str], adjacency: dict[str, list[str]]) -> list[list[str]]:
    """Detect directed cycles using 3-color DFS (0=unvisited, 1=visiting, 2=visited)."""
    state: dict[str, int] = {node: 0 for node in nodes}
    stack: list[str] = []
    cycles: list[list[str]] = []
    seen_signatures: set[tuple[str, ...]] = set()

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)

        for v in adjacency.get(u, []):
            if state[v] == 1:
                idx = stack.index(v)
                cycle = stack[idx:] + [v]
                # Canonicalize rotation so A->B->A and B->A->B don't duplicate
                core = cycle[:-1]
                min_pos = min(range(len(core)), key=lambda i: core[i])
                signature = tuple(core[min_pos:] + core[:min_pos])
                if signature not in seen_signatures:
                    seen_signatures.add(signature)
                    cycles.append(cycle)
            elif state[v] == 0:
                dfs(v)

        stack.pop()
        state[u] = 2

    for node in sorted(nodes):
        if state[node] == 0:
            dfs(node)

    return cycles


def compute_hotspot_score(in_degree: int, branch_count: int, loc: int) -> float:
    """Transparent 0-100 structural risk heuristic combining centrality, logic, and size."""
    impact_pts = min(in_degree * 8.0, 40.0)
    complexity_pts = min(branch_count * 1.75, 35.0)
    size_pts = min(loc / 12.0, 25.0)
    return round(min(100.0, impact_pts + complexity_pts + size_pts), 1)


def explain_hotspot(in_degree: int, branch_count: int, loc: int) -> list[str]:
    """Generate plain-English explanations for a file's hotspot score."""
    reasons: list[str] = []
    if in_degree > 0:
        noun = "file" if in_degree == 1 else "files"
        reasons.append(f"Imported by {in_degree} {noun}")
    if branch_count > 0:
        noun = "branch" if branch_count == 1 else "branches"
        reasons.append(f"{branch_count} conditional/loop {noun}")
    reasons.append(f"{loc} lines of code")
    return reasons


def build_dependency_analysis(
    files: list[tuple[str, str, int, str]],
    precomputed_analyses: Mapping[str, ParsedFileAnalysis] | None = None,
) -> tuple[list[DependencyEdge], dict[str, FileGraphMetrics], list[list[str]]]:
    """
    Analyze a list of (path, language, loc, content) tuples and return:
    (unique_edges, metrics_by_path, directed_cycles).
    """
    known_paths = {path for path, _, _, _ in files}
    adjacency: dict[str, list[str]] = {path: [] for path in known_paths}
    in_degrees: dict[str, int] = {path: 0 for path in known_paths}
    branch_counts: dict[str, int] = {}
    locs: dict[str, int] = {}
    edges: list[DependencyEdge] = []

    for path, language, loc, content in files:
        analysis = (
            precomputed_analyses[path]
            if precomputed_analyses is not None and path in precomputed_analyses
            else analyze_source_file(content, language)
        )
        locs[path] = loc
        branch_counts[path] = analysis.branch_count
        seen_targets: set[str] = set()

        for raw_import in analysis.imports:
            target = resolve_import_to_path(path, language, raw_import, known_paths)
            if target is None or target in seen_targets:
                continue
            seen_targets.add(target)
            adjacency[path].append(target)
            in_degrees[target] += 1
            edges.append(
                DependencyEdge(
                    source_path=path,
                    target_path=target,
                    import_name=raw_import,
                )
            )

    for path in adjacency:
        adjacency[path].sort()

    cycles = find_cycles(list(known_paths), adjacency)
    metrics_by_path: dict[str, FileGraphMetrics] = {}
    for path in known_paths:
        in_deg = in_degrees[path]
        out_deg = len(adjacency[path])
        branches = branch_counts[path]
        loc = locs[path]
        metrics_by_path[path] = FileGraphMetrics(
            path=path,
            branch_count=branches,
            in_degree=in_deg,
            out_degree=out_deg,
            hotspot_score=compute_hotspot_score(in_deg, branches, loc),
            reasons=explain_hotspot(in_deg, branches, loc),
        )

    return edges, metrics_by_path, cycles


def build_mermaid_diagram(
    edges: list[DependencyEdge],
    max_edges: int = 35,
) -> str:
    """Build a deterministic Mermaid flowchart directly from real dependency edges."""
    if not edges:
        return 'flowchart LR\n    empty["No internal module imports detected"]'

    shown_edges = edges[:max_edges]
    node_ids: dict[str, str] = {}

    def get_id(path: str) -> str:
        if path not in node_ids:
            node_ids[path] = f"n{len(node_ids)}"
        return node_ids[path]

    lines = ["flowchart LR"]
    for edge in shown_edges:
        src_id = get_id(edge.source_path)
        tgt_id = get_id(edge.target_path)
        src_label = edge.source_path.replace('"', "'")
        tgt_label = edge.target_path.replace('"', "'")
        lines.append(f'    {src_id}["{src_label}"] --> {tgt_id}["{tgt_label}"]')

    return "\n".join(lines)
