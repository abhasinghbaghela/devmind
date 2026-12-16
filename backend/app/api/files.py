import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.user import User
from app.schemas.code_explorer import (
    AnalyzeResponse,
    CodeFileDetail,
    CodeFileSummary,
    CodeSymbolResponse,
)
from app.services.embedding_service import EmbeddingError
from app.services.git_service import GitCloneError
from app.services.ingestion_service import analyze_repository

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["code-explorer"])


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_repo_endpoint(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyzeResponse:
    """Clone, AST-parse, and vector-index a repository owned by the current user."""
    repo = get_owned_repository(repo_id, current_user, db)

    try:
        summary = analyze_repository(repo, db)
    except GitCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not clone repository. Ensure it exists and is public.",
        ) from exc
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not generate code embeddings. Check your Gemini API key or quota.",
        ) from exc

    return AnalyzeResponse(
        repository=summary.repository,
        files_indexed=summary.files_indexed,
        symbols_indexed=summary.symbols_indexed,
        chunks_indexed=summary.chunks_indexed,
    )


@router.get("/files", response_model=list[CodeFileSummary])
def list_repository_files(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CodeFile]:
    """Return lightweight metadata for all indexed files in a repository."""
    repo = get_owned_repository(repo_id, current_user, db)
    statement = (
        select(CodeFile)
        .where(CodeFile.repo_id == repo.id)
        .order_by(CodeFile.path.asc())
    )
    return list(db.scalars(statement).all())


@router.get("/files/{file_id}", response_model=CodeFileDetail)
def get_repository_file_detail(
    repo_id: uuid.UUID,
    file_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeFileDetail:
    """Return full file content and AST symbols for a single indexed file."""
    repo = get_owned_repository(repo_id, current_user, db)

    code_file = db.scalar(
        select(CodeFile).where(
            CodeFile.id == file_id,
            CodeFile.repo_id == repo.id,
        )
    )
    if code_file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    symbols = list(
        db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.file_id == code_file.id)
            .order_by(CodeSymbol.start_line.asc(), CodeSymbol.end_line.asc())
        ).all()
    )

    return CodeFileDetail(
        id=code_file.id,
        repo_id=code_file.repo_id,
        path=code_file.path,
        language=code_file.language,
        loc=code_file.loc,
        content=code_file.content,
        symbols=[CodeSymbolResponse.model_validate(sym) for sym in symbols],
    )
