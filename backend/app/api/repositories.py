import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.repository import Repository
from app.models.user import User
from app.schemas.repository import (
    RepositoryCreate,
    RepositoryResponse,
    parse_github_repo,
)

router = APIRouter(prefix="/api/repositories", tags=["repositories"])


def _get_owned_repository(
    repo_id: uuid.UUID,
    current_user: User,
    db: Session,
) -> Repository:
    """Fetch a repository only if it belongs to the authenticated user."""
    repo = db.scalar(
        select(Repository).where(
            Repository.id == repo_id,
            Repository.user_id == current_user.id,
        )
    )
    if repo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found",
        )
    return repo


@router.post(
    "",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_repository(
    payload: RepositoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Repository:
    """Register a public GitHub repository for the current user."""
    normalized_url, repo_name = parse_github_repo(payload.github_url)

    existing = db.scalar(
        select(Repository).where(
            Repository.user_id == current_user.id,
            Repository.github_url == normalized_url,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already registered this repository",
        )

    repo = Repository(
        user_id=current_user.id,
        name=repo_name,
        github_url=normalized_url,
        status="pending",
    )
    db.add(repo)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already registered this repository",
        )

    db.refresh(repo)
    return repo


@router.get("", response_model=list[RepositoryResponse])
def list_repositories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Repository]:
    """List all repositories owned by the authenticated user."""
    statement = (
        select(Repository)
        .where(Repository.user_id == current_user.id)
        .order_by(Repository.created_at.desc())
    )
    return list(db.scalars(statement).all())


@router.get("/{repo_id}", response_model=RepositoryResponse)
def get_repository(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Repository:
    """Return a single repository owned by the authenticated user."""
    return _get_owned_repository(repo_id, current_user, db)


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repository(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a repository owned by the authenticated user."""
    repo = _get_owned_repository(repo_id, current_user, db)
    db.delete(repo)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
