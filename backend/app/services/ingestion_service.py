import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.code_call_edge import CodeCallEdge
from app.models.code_chunk import CodeChunk
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.file_dependency import FileDependency
from app.models.repository import Repository
from app.services.ast_parser import ParsedFileAnalysis, analyze_source_file
from app.services.chunker import CodeChunkData, chunk_source_file
from app.services.dependency_graph import build_dependency_analysis, resolve_call_edges
from app.services.embedding_service import EmbeddingError, embed_texts
from app.services.git_service import GitCloneError, clone_and_scan_repository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionSummary:
    """Result summary returned after analyzing a repository snapshot."""

    repository: Repository
    files_indexed: int
    symbols_indexed: int
    chunks_indexed: int


def analyze_repository(
    repo: Repository,
    db: Session,
    on_progress: Callable[[str, int], None] | None = None,
) -> IngestionSummary:
    """Clone a repo, parse AST symbols, embed code chunks, and save to PostgreSQL."""
    repo.status = "analyzing"
    repo.error_message = None
    db.commit()

    if on_progress:
        on_progress("cloning", 15)

    try:
        snapshot = clone_and_scan_repository(repo.github_url)
    except GitCloneError as exc:
        repo.status = "failed"
        repo.error_message = str(exc)[:1000]
        db.commit()
        db.refresh(repo)
        raise

    if on_progress:
        on_progress("parsing", 45)

    file_rows: list[CodeFile] = []
    file_id_by_path: dict[str, uuid.UUID] = {}
    symbol_rows: list[CodeSymbol] = []
    symbol_id_by_key: dict[tuple[str, str, int], uuid.UUID] = {}
    pending_chunks: list[tuple[uuid.UUID, CodeChunkData]] = []

    analyses_by_path: dict[str, ParsedFileAnalysis] = {
        item.path: analyze_source_file(item.content, item.language)
        for item in snapshot.files
    }
    edges, metrics_by_path, _ = build_dependency_analysis(
        [(item.path, item.language, item.loc, item.content) for item in snapshot.files],
        precomputed_analyses=analyses_by_path,
    )
    resolved_calls = resolve_call_edges(analyses_by_path, edges)

    for item in snapshot.files:
        file_id = uuid.uuid4()
        file_id_by_path[item.path] = file_id
        metrics = metrics_by_path[item.path]
        file_rows.append(
            CodeFile(
                id=file_id,
                repo_id=repo.id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                content=item.content,
                branch_count=metrics.branch_count,
                in_degree=metrics.in_degree,
                out_degree=metrics.out_degree,
                hotspot_score=metrics.hotspot_score,
            )
        )

        parsed_symbols = analyses_by_path[item.path].symbols
        for sym in parsed_symbols:
            sym_id = uuid.uuid4()
            symbol_id_by_key[(item.path, sym.name, sym.start_line)] = sym_id
            symbol_rows.append(
                CodeSymbol(
                    id=sym_id,
                    file_id=file_id,
                    repo_id=repo.id,
                    name=sym.name,
                    symbol_type=sym.symbol_type,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                )
            )

        for chunk in chunk_source_file(
            item.path,
            item.language,
            item.content,
            parsed_symbols,
        ):
            pending_chunks.append((file_id, chunk))

    # Generate embeddings BEFORE replacing the old snapshot; degrade gracefully on quota errors
    if on_progress:
        on_progress("embedding", 70)

    embedding_notice: str | None = None
    try:
        vectors: list[list[float] | None] = list(
            embed_texts(
                [chunk.content for _, chunk in pending_chunks],
                task_type="RETRIEVAL_DOCUMENT",
            )
        )
    except EmbeddingError as exc:
        logger.warning("Skipping vector embeddings for repo %s: %s", repo.id, exc)
        vectors = [None] * len(pending_chunks)
        embedding_notice = (
            "Indexed AST, dependency graph, and keyword search (vector embeddings skipped: "
            f"{str(exc)[:180]}). Click Re-analyze later when Gemini quota resets."
        )

    if on_progress:
        on_progress("saving", 90)

    chunk_rows = [
        CodeChunk(
            repo_id=repo.id,
            file_id=file_id,
            file_path=chunk.file_path,
            language=chunk.language,
            symbol_name=chunk.symbol_name,
            chunk_type=chunk.chunk_type,
            start_line=chunk.start_line,
            end_line=chunk.end_line,
            content=chunk.content,
            embedding=vector,
        )
        for (file_id, chunk), vector in zip(pending_chunks, vectors, strict=True)
    ]
    dependency_rows = [
        FileDependency(
            repo_id=repo.id,
            source_file_id=file_id_by_path[edge.source_path],
            target_file_id=file_id_by_path[edge.target_path],
            import_name=edge.import_name,
        )
        for edge in edges
    ]
    call_edge_rows = [
        CodeCallEdge(
            repo_id=repo.id,
            source_file_id=file_id_by_path[call.source_file_path],
            caller_symbol_id=(
                symbol_id_by_key.get(
                    (call.source_file_path, call.caller_name, call.caller_start_line)
                )
                if call.caller_start_line is not None
                else None
            ),
            caller_name=call.caller_name,
            target_file_id=file_id_by_path[call.target_file_path],
            callee_symbol_id=symbol_id_by_key[
                (call.target_file_path, call.callee_name, call.callee_start_line)
            ],
            callee_name=call.callee_name,
            line_number=call.line_number,
        )
        for call in resolved_calls
        if (call.target_file_path, call.callee_name, call.callee_start_line)
        in symbol_id_by_key
    ]

    # Clear previous snapshot files (CASCADE removes symbols, chunks, dependencies, call edges)
    db.execute(delete(CodeFile).where(CodeFile.repo_id == repo.id))
    db.flush()

    if file_rows:
        db.add_all(file_rows)
        db.flush()
    if symbol_rows:
        db.add_all(symbol_rows)
        db.flush()
    if chunk_rows:
        db.add_all(chunk_rows)
    if dependency_rows:
        db.add_all(dependency_rows)
    if call_edge_rows:
        db.add_all(call_edge_rows)

    repo.status = "ready"
    repo.default_branch = snapshot.branch
    repo.commit_sha = snapshot.commit_sha
    repo.last_indexed_at = datetime.now(timezone.utc)
    repo.error_message = embedding_notice
    repo.architecture_summary = None  # Invalidate cached overview for new snapshot

    db.commit()
    db.refresh(repo)

    return IngestionSummary(
        repository=repo,
        files_indexed=len(file_rows),
        symbols_indexed=len(symbol_rows),
        chunks_indexed=len(chunk_rows),
    )
