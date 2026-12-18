import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.file_dependency import FileDependency
from app.models.user import User
from app.schemas.insights import (
    BugInvestigationRequest,
    BugInvestigationResponse,
    CodeReviewResponse,
    CoverageInsightsResponse,
    CoveredFileItem,
    ReviewFileRequest,
    ReviewFindingItem,
    SuspectLocationItem,
    UntestedHotspotItem,
)
from app.services.bug_investigation_service import investigate_repository_bug
from app.services.coverage_service import CoverageFileInput, compute_coverage_insights
from app.services.embedding_service import EmbeddingError
from app.services.llm_service import LLMError
from app.services.review_service import review_code_file

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["insights"])


@router.get("/coverage-insights", response_model=CoverageInsightsResponse)
def get_coverage_insights(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoverageInsightsResponse:
    """Analyze test-to-source coverage links and highlight untested hotspots."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before viewing coverage insights",
        )

    files = list(
        db.scalars(select(CodeFile).where(CodeFile.repo_id == repo.id)).all()
    )
    file_by_id = {f.id: f for f in files}

    dep_rows = list(
        db.scalars(
            select(FileDependency).where(FileDependency.repo_id == repo.id)
        ).all()
    )
    edges = [
        (file_by_id[dep.source_file_id].path, file_by_id[dep.target_file_id].path)
        for dep in dep_rows
        if dep.source_file_id in file_by_id and dep.target_file_id in file_by_id
    ]

    inputs = [
        CoverageFileInput(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            branch_count=f.branch_count,
            in_degree=f.in_degree,
            hotspot_score=f.hotspot_score,
        )
        for f in files
    ]
    report = compute_coverage_insights(inputs, edges)

    return CoverageInsightsResponse(
        repo_id=repo.id,
        repo_name=repo.name,
        total_source_files=report.total_source_files,
        total_test_files=report.total_test_files,
        tested_source_files=report.tested_source_files,
        untested_source_files=report.untested_source_files,
        coverage_ratio_pct=report.coverage_ratio_pct,
        test_files=report.test_files,
        covered_files=[
            CoveredFileItem(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                hotspot_score=item.hotspot_score,
                matched_tests=item.matched_tests,
                match_reasons=item.match_reasons,
            )
            for item in report.covered_files
        ],
        untested_hotspots=[
            UntestedHotspotItem(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                branch_count=item.branch_count,
                in_degree=item.in_degree,
                hotspot_score=item.hotspot_score,
                reasons=item.reasons,
            )
            for item in report.untested_hotspots
        ],
    )


@router.post("/files/{file_id}/review", response_model=CodeReviewResponse)
def review_repository_file(
    repo_id: uuid.UUID,
    file_id: uuid.UUID,
    payload: ReviewFileRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CodeReviewResponse:
    """Run an AI code review on an indexed file (or a specific symbol inside it)."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before reviewing files",
        )

    code_file = db.scalar(
        select(CodeFile).where(CodeFile.id == file_id, CodeFile.repo_id == repo.id)
    )
    if code_file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    request_data = payload or ReviewFileRequest()
    target_symbol: tuple[str, int, int] | None = None
    if request_data.symbol_id is not None:
        symbol = db.scalar(
            select(CodeSymbol).where(
                CodeSymbol.id == request_data.symbol_id,
                CodeSymbol.file_id == code_file.id,
            )
        )
        if symbol is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Symbol not found",
            )
        target_symbol = (symbol.name, symbol.start_line, symbol.end_line)

    symbols = [
        (sym.name, sym.symbol_type, sym.start_line, sym.end_line)
        for sym in db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.file_id == code_file.id)
            .order_by(CodeSymbol.start_line.asc())
        ).all()
    ]

    caller_paths = sorted(
        db.scalars(
            select(CodeFile.path)
            .join(FileDependency, FileDependency.source_file_id == CodeFile.id)
            .where(
                FileDependency.repo_id == repo.id,
                FileDependency.target_file_id == code_file.id,
            )
        ).all()
    )
    callee_paths = sorted(
        db.scalars(
            select(CodeFile.path)
            .join(FileDependency, FileDependency.target_file_id == CodeFile.id)
            .where(
                FileDependency.repo_id == repo.id,
                FileDependency.source_file_id == code_file.id,
            )
        ).all()
    )

    try:
        verified = review_code_file(
            file_path=code_file.path,
            language=code_file.language,
            loc=code_file.loc,
            content=code_file.content,
            branch_count=code_file.branch_count,
            in_degree=code_file.in_degree,
            out_degree=code_file.out_degree,
            hotspot_score=code_file.hotspot_score,
            symbols=symbols,
            callers=caller_paths,
            callees=callee_paths,
            target_symbol=target_symbol,
            focus=request_data.focus,
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not generate code review. Check your Gemini API key or quota.",
        ) from exc

    return CodeReviewResponse(
        file_id=str(code_file.id),
        path=code_file.path,
        language=code_file.language,
        loc=code_file.loc,
        hotspot_score=code_file.hotspot_score,
        symbol_name=target_symbol[0] if target_symbol else None,
        summary=verified.summary,
        findings=[
            ReviewFindingItem(
                severity=finding.severity,
                category=finding.category,
                title=finding.title,
                start_line=finding.start_line,
                end_line=finding.end_line,
                explanation=finding.explanation,
                suggestion=finding.suggestion,
            )
            for finding in verified.findings
        ],
    )


@router.post("/investigate-bug", response_model=BugInvestigationResponse)
def investigate_bug_endpoint(
    repo_id: uuid.UUID,
    payload: BugInvestigationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BugInvestigationResponse:
    """Analyze a stack trace or error message against indexed repository code."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before investigating bugs",
        )

    try:
        result = investigate_repository_bug(
            repo=repo,
            error_text=payload.error_text,
            db=db,
            hint_file_path=payload.file_path,
        )
    except (LLMError, EmbeddingError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not investigate bug. Check your Gemini API key or quota.",
        ) from exc

    return BugInvestigationResponse(
        repo_id=repo.id,
        matched_traceback_files=result.matched_traceback_files,
        likely_root_cause=result.likely_root_cause,
        confidence=result.confidence,
        suspect_locations=[
            SuspectLocationItem(
                file_id=loc.file_id,
                file_path=loc.file_path,
                start_line=loc.start_line,
                end_line=loc.end_line,
                reason=loc.reason,
            )
            for loc in result.suspect_locations
        ],
        investigation_steps=result.investigation_steps,
        suggested_fix=result.suggested_fix,
    )
