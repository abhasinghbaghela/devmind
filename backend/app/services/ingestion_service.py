import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.repository import Repository
from app.services.ast_parser import extract_symbols
from app.services.git_service import GitCloneError, clone_and_scan_repository


@dataclass(frozen=True)
class IngestionSummary:
    """Result summary returned after analyzing a repository snapshot."""

    repository: Repository
    files_indexed: int
    symbols_indexed: int


def analyze_repository(repo: Repository, db: Session) -> IngestionSummary:
    """Clone a repository, parse AST symbols, and store the snapshot in PostgreSQL."""
    repo.status = "analyzing"
    repo.error_message = None
    db.commit()

    try:
        snapshot = clone_and_scan_repository(repo.github_url)
    except GitCloneError as exc:
        repo.status = "failed"
        repo.error_message = str(exc)[:1000]
        db.commit()
        db.refresh(repo)
        raise

    # Clear previous snapshot files (CASCADE removes old code_symbols automatically)
    db.execute(delete(CodeFile).where(CodeFile.repo_id == repo.id))
    db.flush()

    file_rows: list[CodeFile] = []
    symbol_rows: list[CodeSymbol] = []

    for item in snapshot.files:
        file_id = uuid.uuid4()
        file_rows.append(
            CodeFile(
                id=file_id,
                repo_id=repo.id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                content=item.content,
            )
        )

        for sym in extract_symbols(item.content, item.language):
            symbol_rows.append(
                CodeSymbol(
                    file_id=file_id,
                    repo_id=repo.id,
                    name=sym.name,
                    symbol_type=sym.symbol_type,
                    start_line=sym.start_line,
                    end_line=sym.end_line,
                )
            )

    if file_rows:
        db.add_all(file_rows)
        db.flush()
    if symbol_rows:
        db.add_all(symbol_rows)

    repo.status = "ready"
    repo.default_branch = snapshot.branch
    repo.commit_sha = snapshot.commit_sha
    repo.last_indexed_at = datetime.now(timezone.utc)
    repo.error_message = None

    db.commit()
    db.refresh(repo)

    return IngestionSummary(
        repository=repo,
        files_indexed=len(file_rows),
        symbols_indexed=len(symbol_rows),
    )
