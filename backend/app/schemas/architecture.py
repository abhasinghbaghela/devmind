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
