import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.core.config import get_async_worker_mode
from app.core.rate_limit import rate_limit
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.ingestion_job import IngestionJob
from app.models.user import User
from app.schemas.code_explorer import (
    CodeFileDetail,
    CodeFileSummary,
    CodeSymbolResponse,
    IngestionJobResponse,
)
from app.worker.tasks import analyze_repository_task, execute_ingestion_job

STALE_QUEUED_AGE = timedelta(seconds=60)
STALE_RUNNING_AGE = timedelta(minutes=10)

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["code-explorer"])


@router.post(
    "/analyze",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit("repo:analyze", max_requests=10, window_seconds=60, per_user=True))],
)
def analyze_repo_endpoint(
    repo_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestionJob:
    """Queue an asynchronous Celery job to clone, parse, and index a repository."""
    repo = get_owned_repository(repo_id, current_user, db)

    active_job = db.scalar(
        select(IngestionJob)
        .where(
            IngestionJob.repo_id == repo.id,
            IngestionJob.status.in_(["queued", "running"]),
        )
        .order_by(IngestionJob.created_at.desc())
    )
    if active_job is not None:
        now = datetime.now(timezone.utc)
        created_at = active_job.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        age = now - created_at
        is_stale = (
            (active_job.status == "queued" and age > STALE_QUEUED_AGE)
            or (active_job.status == "running" and age > STALE_RUNNING_AGE)
        )
        if not is_stale:
            return active_job

        active_job.status = "failed"
        active_job.current_step = "failed"
        active_job.error_message = "Previous job timed out or worker restarted before completing."
        active_job.finished_at = now
        db.commit()

    job = IngestionJob(
        repo_id=repo.id,
        user_id=current_user.id,
        status="queued",
        current_step="queued",
        progress_pct=0,
    )
    repo.status = "queued"
    repo.error_message = None
    db.add(job)
    db.commit()
    db.refresh(job)

    if get_async_worker_mode() == "inprocess":
        background_tasks.add_task(execute_ingestion_job, str(job.id))
    else:
        try:
            analyze_repository_task.delay(str(job.id))
        except Exception as exc:
            job.status = "failed"
            job.current_step = "failed"
            job.error_message = "Background queue (Redis) is unavailable"
            repo.status = "failed"
            repo.error_message = job.error_message
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Background queue is unavailable. Ensure Redis is running.",
            ) from exc

    return job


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
