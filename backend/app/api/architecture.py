import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.core.rate_limit import rate_limit
from app.models.code_call_edge import CodeCallEdge
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.file_dependency import FileDependency
from app.models.user import User
from app.schemas.architecture import (
    ArchitectureEdge,
    ArchitectureResponse,
    ArchitectureSummaryResponse,
    GraphSymbolSummary,
    HotspotFileItem,
    InteractiveGraphNode,
    InteractiveGraphResponse,
    SymbolCallEdgeItem,
)
from app.services.dependency_graph import (
    DependencyEdge,
    build_mermaid_diagram,
    compute_dependency_depths,
    explain_hotspot,
    find_cycles,
)
from app.services.llm_service import LLMError, stream_rag_answer

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["architecture"])

ARCHITECTURE_SYSTEM_PROMPT = """You are DevMind, a senior software architect writing clear, concise onboarding documentation for a repository.
Ground your summary strictly in the provided file list, dependency edges, and AST symbols.
Organize the Markdown into 4 short sections:
1. **Purpose & High-Level Structure**
2. **Core Entry Points & Modules**
3. **Key Dependency Flows**
4. **Architectural Observations / Hotspots**"""


def _load_graph_primitives(
    repo_id: uuid.UUID,
    db: Session,
) -> tuple[
    list[CodeFile],
    dict[uuid.UUID, CodeFile],
    dict[str, list[str]],
    list[ArchitectureEdge],
    list[DependencyEdge],
    list[list[str]],
]:
    files = list(
        db.scalars(select(CodeFile).where(CodeFile.repo_id == repo_id)).all()
    )
    file_by_id = {f.id: f for f in files}
    dep_rows = list(
        db.scalars(
            select(FileDependency).where(FileDependency.repo_id == repo_id)
        ).all()
    )

    adjacency: dict[str, list[str]] = {f.path: [] for f in files}
    edges_dto: list[ArchitectureEdge] = []
    diagram_edges: list[DependencyEdge] = []

    for dep in dep_rows:
        src_file = file_by_id.get(dep.source_file_id)
        tgt_file = file_by_id.get(dep.target_file_id)
        if src_file is None or tgt_file is None:
            continue
        adjacency[src_file.path].append(tgt_file.path)
        edges_dto.append(
            ArchitectureEdge(
                source_file_id=str(src_file.id),
                source_path=src_file.path,
                target_file_id=str(tgt_file.id),
                target_path=tgt_file.path,
                import_name=dep.import_name,
            )
        )
        diagram_edges.append(
            DependencyEdge(
                source_path=src_file.path,
                target_path=tgt_file.path,
                import_name=dep.import_name,
            )
        )

    edges_dto.sort(key=lambda e: (e.source_path, e.target_path))
    diagram_edges.sort(key=lambda e: (e.source_path, e.target_path))
    for path in adjacency:
        adjacency[path].sort()

    cycles = find_cycles(list(adjacency.keys()), adjacency)
    return files, file_by_id, adjacency, edges_dto, diagram_edges, cycles


@router.get("/architecture", response_model=ArchitectureResponse)
def get_repository_architecture(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ArchitectureResponse:
    """Return dependency graph edges, cycles, Mermaid diagram, and hotspot files."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before viewing architecture",
        )

    files, _file_by_id, _adj, edges_dto, diagram_edges, cycles = _load_graph_primitives(
        repo.id, db
    )
    language_counts = dict(sorted(Counter(f.language for f in files).items()))
    mermaid = build_mermaid_diagram(diagram_edges)

    hotspots = [
        HotspotFileItem(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            branch_count=f.branch_count,
            in_degree=f.in_degree,
            out_degree=f.out_degree,
            hotspot_score=f.hotspot_score,
            reasons=explain_hotspot(f.in_degree, f.branch_count, f.loc),
        )
        for f in sorted(files, key=lambda item: (-item.hotspot_score, item.path))
    ]

    return ArchitectureResponse(
        repo_id=repo.id,
        repo_name=repo.name,
        total_files=len(files),
        total_edges=len(edges_dto),
        language_breakdown=language_counts,
        cycles=cycles,
        mermaid_diagram=mermaid,
        edges=edges_dto,
        hotspots=hotspots,
        architecture_summary=repo.architecture_summary,
    )


@router.post(
    "/architecture/summary",
    response_model=ArchitectureSummaryResponse,
    dependencies=[Depends(rate_limit("ai:architecture_summary", max_requests=15, window_seconds=60, per_user=True))],
)
def generate_architecture_summary(
    repo_id: uuid.UUID,
    refresh: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ArchitectureSummaryResponse:
    """Generate (or return cached) AI Markdown architecture overview for a repository."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before generating an overview",
        )

    if repo.architecture_summary and not refresh:
        return ArchitectureSummaryResponse(
            architecture_summary=repo.architecture_summary
        )

    files = list(
        db.scalars(
            select(CodeFile)
            .where(CodeFile.repo_id == repo.id)
            .order_by(CodeFile.hotspot_score.desc(), CodeFile.path.asc())
        ).all()
    )
    file_by_id = {f.id: f for f in files}
    dep_rows = list(
        db.scalars(
            select(FileDependency).where(FileDependency.repo_id == repo.id)
        ).all()
    )
    symbols = list(
        db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.repo_id == repo.id)
            .order_by(CodeSymbol.start_line.asc())
            .limit(80)
        ).all()
    )

    file_lines = [
        f"- {f.path} ({f.language}, {f.loc} loc, in_degree={f.in_degree}, out_degree={f.out_degree}, score={f.hotspot_score})"
        for f in files[:30]
    ]
    edge_lines = [
        f"- {file_by_id[d.source_file_id].path} -> {file_by_id[d.target_file_id].path}"
        for d in dep_rows[:40]
        if d.source_file_id in file_by_id and d.target_file_id in file_by_id
    ]
    symbol_lines = [
        f"- {file_by_id[s.file_id].path}: {s.symbol_type} {s.name} (L{s.start_line}-{s.end_line})"
        for s in symbols
        if s.file_id in file_by_id
    ]

    prompt = (
        f"Repository: {repo.name} (branch: {repo.default_branch or 'default'})\n"
        f"Total indexed files: {len(files)}\n\n"
        f"Top files & metrics:\n" + ("\n".join(file_lines) or "None") + "\n\n"
        f"Internal dependency edges:\n" + ("\n".join(edge_lines) or "None") + "\n\n"
        f"Key AST symbols:\n" + ("\n".join(symbol_lines) or "None")
    )

    try:
        summary = "".join(stream_rag_answer(ARCHITECTURE_SYSTEM_PROMPT, prompt)).strip()
    except LLMError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    if not summary:
        summary = "No architecture summary could be generated."

    repo.architecture_summary = summary
    db.commit()
    return ArchitectureSummaryResponse(architecture_summary=summary)


@router.get("/graph", response_model=InteractiveGraphResponse)
def get_interactive_graph(
    repo_id: uuid.UUID,
    max_nodes: int = Query(default=120, ge=10, le=300),
    search: str | None = Query(default=None, max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InteractiveGraphResponse:
    """Return interactive graph nodes, dependency depths, file imports, and symbol call edges."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before viewing the interactive graph",
        )

    files, file_by_id, adjacency, edges_dto, _diagram_edges, cycles = (
        _load_graph_primitives(repo.id, db)
    )
    depths = compute_dependency_depths(list(adjacency.keys()), adjacency)
    cycle_paths = {path for cycle in cycles for path in cycle}

    query_text = (search or "").strip().lower()
    ranked_files = sorted(
        files,
        key=lambda f: (-f.hotspot_score, depths.get(f.path, 0), f.path),
    )
    if query_text:
        ranked_files = [f for f in ranked_files if query_text in f.path.lower()]

    selected_files = ranked_files[:max_nodes]
    selected_ids = {f.id for f in selected_files}

    symbols = list(
        db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.repo_id == repo.id)
            .order_by(CodeSymbol.start_line.asc())
        ).all()
    )
    symbols_by_file: dict[uuid.UUID, list[GraphSymbolSummary]] = {}
    for sym in symbols:
        if sym.file_id not in selected_ids:
            continue
        symbols_by_file.setdefault(sym.file_id, []).append(
            GraphSymbolSummary(
                id=str(sym.id),
                name=sym.name,
                symbol_type=sym.symbol_type,
                start_line=sym.start_line,
                end_line=sym.end_line,
            )
        )

    nodes_dto = [
        InteractiveGraphNode(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            branch_count=f.branch_count,
            in_degree=f.in_degree,
            out_degree=f.out_degree,
            depth=depths.get(f.path, 0),
            hotspot_score=f.hotspot_score,
            in_cycle=f.path in cycle_paths,
            symbols=symbols_by_file.get(f.id, [])[:25],
        )
        for f in sorted(selected_files, key=lambda item: (depths.get(item.path, 0), item.path))
    ]

    filtered_import_edges = [
        edge
        for edge in edges_dto
        if uuid.UUID(edge.source_file_id) in selected_ids
        and uuid.UUID(edge.target_file_id) in selected_ids
    ]

    call_rows = list(
        db.scalars(
            select(CodeCallEdge)
            .where(CodeCallEdge.repo_id == repo.id)
            .order_by(CodeCallEdge.line_number.asc())
        ).all()
    )
    call_edges_dto: list[SymbolCallEdgeItem] = []
    for call in call_rows:
        if call.source_file_id not in selected_ids or call.target_file_id not in selected_ids:
            continue
        src_file = file_by_id.get(call.source_file_id)
        tgt_file = file_by_id.get(call.target_file_id)
        if src_file is None or tgt_file is None:
            continue
        call_edges_dto.append(
            SymbolCallEdgeItem(
                id=str(call.id),
                source_file_id=str(src_file.id),
                source_path=src_file.path,
                caller_symbol_id=str(call.caller_symbol_id) if call.caller_symbol_id else None,
                caller_name=call.caller_name,
                target_file_id=str(tgt_file.id),
                target_path=tgt_file.path,
                callee_symbol_id=str(call.callee_symbol_id),
                callee_name=call.callee_name,
                line_number=call.line_number,
            )
        )

    max_depth = max((n.depth for n in nodes_dto), default=0)
    return InteractiveGraphResponse(
        repo_id=repo.id,
        repo_name=repo.name,
        total_files=len(files),
        total_import_edges=len(filtered_import_edges),
        total_call_edges=len(call_edges_dto),
        max_depth=max_depth,
        cycles=cycles,
        nodes=nodes_dto,
        import_edges=filtered_import_edges,
        call_edges=call_edges_dto,
    )
