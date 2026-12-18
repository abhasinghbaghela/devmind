import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.models.ingestion_job import IngestionJob
from app.models.user import User
from app.schemas.code_explorer import IngestionJobResponse

router = APIRouter(prefix="/api", tags=["jobs"])


@router.get("/jobs/{job_id}", response_model=IngestionJobResponse)
def get_job_status(
    job_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestionJob:
    """Return status and progress for an ingestion job owned by the current user."""
    job = db.scalar(
        select(IngestionJob).where(
            IngestionJob.id == job_id,
            IngestionJob.user_id == current_user.id,
        )
    )
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return job


@router.get(
    "/repositories/{repo_id}/jobs",
    response_model=list[IngestionJobResponse],
)
def list_repository_jobs(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[IngestionJob]:
    """List recent ingestion jobs for a repository owned by the current user."""
    repo = get_owned_repository(repo_id, current_user, db)
    statement = (
        select(IngestionJob)
        .where(
            IngestionJob.repo_id == repo.id,
            IngestionJob.user_id == current_user.id,
        )
        .order_by(IngestionJob.created_at.desc())
        .limit(10)
    )
    return list(db.scalars(statement).all())
