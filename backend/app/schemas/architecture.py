import uuid

from pydantic import BaseModel


class ArchitectureEdge(BaseModel):
    """Directed dependency edge between two indexed repository files."""

    source_file_id: str
    source_path: str
    target_file_id: str
    target_path: str
    import_name: str


class HotspotFileItem(BaseModel):
    """Ranked high-impact or complex file with explainable heuristic reasons."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    out_degree: int
    hotspot_score: float
    reasons: list[str]


class ArchitectureResponse(BaseModel):
    """Complete structural overview, dependency graph, cycles, and hotspots."""

    repo_id: uuid.UUID
    repo_name: str
    total_files: int
    total_edges: int
    language_breakdown: dict[str, int]
    cycles: list[list[str]]
    mermaid_diagram: str
    edges: list[ArchitectureEdge]
    hotspots: list[HotspotFileItem]
    architecture_summary: str | None


class ArchitectureSummaryResponse(BaseModel):
    """AI-generated (and cached) Markdown architecture documentation."""

    architecture_summary: str


class GraphSymbolSummary(BaseModel):
    """Compact symbol metadata attached to a file node in the interactive graph."""

    id: str
    name: str
    symbol_type: str
    start_line: int
    end_line: int


class InteractiveGraphNode(BaseModel):
    """File node with dependency depth, cycle flag, metrics, and AST symbols."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    out_degree: int
    depth: int
    hotspot_score: float
    in_cycle: bool
    symbols: list[GraphSymbolSummary]


class SymbolCallEdgeItem(BaseModel):
    """Directed intra-repository function/method/component call edge."""

    id: str
    source_file_id: str
    source_path: str
    caller_symbol_id: str | None
    caller_name: str
    target_file_id: str
    target_path: str
    callee_symbol_id: str
    callee_name: str
    line_number: int


class InteractiveGraphResponse(BaseModel):
    """Complete interactive codebase graph combining file imports, depths, and symbol calls."""

    repo_id: uuid.UUID
    repo_name: str
    total_files: int
    total_import_edges: int
    total_call_edges: int
    max_depth: int
    cycles: list[list[str]]
    nodes: list[InteractiveGraphNode]
    import_edges: list[ArchitectureEdge]
    call_edges: list[SymbolCallEdgeItem]
