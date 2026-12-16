import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.models.user import User
from app.schemas.code_explorer import SearchRequest, SearchResponse, SearchResultItem
from app.services.embedding_service import EmbeddingError
from app.services.search_service import hybrid_search_repository

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["search"])


@router.post("/search", response_model=SearchResponse)
def search_repository_code(
    repo_id: uuid.UUID,
    payload: SearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SearchResponse:
    """Search an analyzed repository using pgvector similarity and SQL symbol matching."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before searching",
        )

    try:
        hits = hybrid_search_repository(
            repo_id=repo.id,
            query=payload.query,
            db=db,
            limit=payload.limit,
        )
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not embed search query. Check your Gemini API key or quota.",
        ) from exc

    results = [
        SearchResultItem(
            id=hit.chunk.id,
            file_id=hit.chunk.file_id,
            file_path=hit.chunk.file_path,
            language=hit.chunk.language,
            symbol_name=hit.chunk.symbol_name,
            chunk_type=hit.chunk.chunk_type,
            start_line=hit.chunk.start_line,
            end_line=hit.chunk.end_line,
            content=hit.chunk.content,
            score=hit.score,
            match_type=hit.match_type,
        )
        for hit in hits
    ]
    return SearchResponse(query=payload.query, results=results)
