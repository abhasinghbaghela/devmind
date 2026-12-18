import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.ingestion_job import IngestionJob
from app.models.repository import Repository
from app.services.embedding_service import EmbeddingError
from app.services.git_service import GitCloneError
from app.services.ingestion_service import analyze_repository
from app.worker.celery_app import celery_app


def run_ingestion_job(job_id: str, db: Session) -> dict[str, object]:
    """Execute one ingestion job and persist step progress into PostgreSQL."""
    job = db.get(IngestionJob, uuid.UUID(job_id))
    if job is None:
        return {"status": "missing"}

    repo = db.get(Repository, job.repo_id)
    if repo is None:
        job.status = "failed"
        job.current_step = "failed"
        job.error_message = "Repository not found"
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "failed"}

    def report_progress(step: str, pct: int) -> None:
        job.status = "running"
        job.current_step = step
        job.progress_pct = pct
        db.commit()

    try:
        summary = analyze_repository(repo, db, on_progress=report_progress)
    except (GitCloneError, EmbeddingError) as exc:
        job.status = "failed"
        job.current_step = "failed"
        job.error_message = str(exc)[:1000]
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "failed", "error": job.error_message}
    except Exception as exc:
        repo.status = "failed"
        repo.error_message = f"Unexpected error: {exc}"[:1000]
        job.status = "failed"
        job.current_step = "failed"
        job.error_message = repo.error_message
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
        return {"status": "failed", "error": job.error_message}

    job.status = "completed"
    job.current_step = "completed"
    job.progress_pct = 100
    job.files_indexed = summary.files_indexed
    job.symbols_indexed = summary.symbols_indexed
    job.chunks_indexed = summary.chunks_indexed
    job.error_message = None
    job.finished_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "status": "completed",
        "files_indexed": summary.files_indexed,
        "symbols_indexed": summary.symbols_indexed,
        "chunks_indexed": summary.chunks_indexed,
    }


def execute_ingestion_job(job_id: str) -> dict[str, object]:
    """Open an isolated DB session and execute one ingestion job."""
    with SessionLocal() as db:
        return run_ingestion_job(job_id, db)


@celery_app.task(name="devmind.analyze_repository")
def analyze_repository_task(job_id: str) -> dict[str, object]:
    """Celery task wrapper for distributed background workers."""
    return execute_ingestion_job(job_id)
