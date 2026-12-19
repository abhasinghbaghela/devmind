import uuid

from fastapi import APIRouter, Body, Depends, HTTPException, status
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
from app.schemas.insights import (
    AnalyzePRRequest,
    BlastRadiusRequest,
    BlastRadiusResponse,
    BugInvestigationRequest,
    BugInvestigationResponse,
    CodeReviewResponse,
    CoverageInsightsResponse,
    CoveredFileItem,
    GeneratedTestCaseSchema,
    GeneratedTestsResponse,
    GenerateTestsRequest,
    ImpactedFileItem,
    PRAnalysisResponse,
    PRChangedFileItem,
    PRReviewCommentItem,
    PRReviewSummaryItem,
    PRRiskFactorItem,
    PRRiskScorecard,
    RecommendedTestItemSchema,
    ReviewFileRequest,
    ReviewFindingItem,
    RiskyModificationItemSchema,
    SuspectLocationItem,
    TestBranchPointSchema,
    UntestedHotspotItem,
)
from app.services.blast_radius_service import (
    BlastRadiusFileInput,
    BlastRadiusReport,
    compute_blast_radius,
)
from app.services.bug_investigation_service import investigate_repository_bug
from app.services.coverage_service import CoverageFileInput, compute_coverage_insights
from app.services.embedding_service import EmbeddingError
from app.services.github_pr_service import (
    GitHubPRError,
    PRInputError,
    fetch_github_pull_request,
    parse_pr_reference,
    review_pull_request,
)
from app.services.llm_service import LLMError
from app.services.pr_risk_service import (
    IndexedSymbolRef,
    PRChangedFileMetricInput,
    PRRiskFileInput,
    compute_pr_risk_report,
)
from app.services.review_service import review_code_file
from app.services.test_gen_service import generate_unit_test_candidates

router = APIRouter(prefix="/api/repositories/{repo_id}", tags=["insights"])


def _load_repo_files_and_edges(
    repo_id: uuid.UUID,
    db: Session,
) -> tuple[list[CodeFile], list[tuple[str, str]]]:
    files = list(
        db.scalars(select(CodeFile).where(CodeFile.repo_id == repo_id)).all()
    )
    file_by_id = {f.id: f for f in files}
    dep_rows = list(
        db.scalars(
            select(FileDependency).where(FileDependency.repo_id == repo_id)
        ).all()
    )
    edges = [
        (file_by_id[dep.source_file_id].path, file_by_id[dep.target_file_id].path)
        for dep in dep_rows
        if dep.source_file_id in file_by_id and dep.target_file_id in file_by_id
    ]
    return files, edges


def _to_blast_radius_response(report: BlastRadiusReport) -> BlastRadiusResponse:
    return BlastRadiusResponse(
        changed_files=report.changed_files,
        unmatched_paths=report.unmatched_paths,
        direct_impacted=[
            ImpactedFileItem(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                hotspot_score=item.hotspot_score,
                hop_distance=item.hop_distance,
                via_path=item.via_path,
            )
            for item in report.direct_impacted
        ],
        transitive_impacted=[
            ImpactedFileItem(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                hotspot_score=item.hotspot_score,
                hop_distance=item.hop_distance,
                via_path=item.via_path,
            )
            for item in report.transitive_impacted
        ],
        impacted_tests=report.impacted_tests,
        affected_hotspots=[
            ImpactedFileItem(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                hotspot_score=item.hotspot_score,
                hop_distance=item.hop_distance,
                via_path=item.via_path,
            )
            for item in report.affected_hotspots
        ],
        total_impacted_files=report.total_impacted_files,
        risk_level=report.risk_level,
        risk_reasons=report.risk_reasons,
    )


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

    files, edges = _load_repo_files_and_edges(repo.id, db)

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


@router.post(
    "/files/{file_id}/review",
    response_model=CodeReviewResponse,
    dependencies=[Depends(rate_limit("ai:review", max_requests=20, window_seconds=60, per_user=True))],
)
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
            status_code=exc.status_code,
            detail=str(exc),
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


@router.post(
    "/files/{file_id}/generate-tests",
    response_model=GeneratedTestsResponse,
    dependencies=[Depends(rate_limit("ai:generate_tests", max_requests=15, window_seconds=60, per_user=True))],
)
def generate_tests_for_file(
    repo_id: uuid.UUID,
    file_id: uuid.UUID,
    payload: GenerateTestsRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedTestsResponse:
    """Generate editable, statically syntax-checked unit test candidates (safe mode, no execution)."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before generating unit tests",
        )

    code_file = db.scalar(
        select(CodeFile).where(CodeFile.id == file_id, CodeFile.repo_id == repo.id)
    )
    if code_file is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    request_data = payload or GenerateTestsRequest()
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
    call_edge_rows = db.execute(
        select(
            CodeCallEdge.caller_name,
            CodeFile.path,
            CodeCallEdge.callee_name,
            CodeCallEdge.line_number,
        )
        .join(CodeFile, CodeCallEdge.target_file_id == CodeFile.id)
        .where(
            CodeCallEdge.repo_id == repo.id,
            CodeCallEdge.source_file_id == code_file.id,
        )
        .order_by(CodeCallEdge.line_number.asc())
        .limit(30)
    ).all()

    try:
        generated = generate_unit_test_candidates(
            file_path=code_file.path,
            language=code_file.language,
            loc=code_file.loc,
            content=code_file.content,
            symbols=symbols,
            callees=callee_paths,
            call_edges=[(r[0], r[1], r[2], r[3]) for r in call_edge_rows],
            target_symbol=target_symbol,
            focus=request_data.focus,
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    return GeneratedTestsResponse(
        file_id=str(code_file.id),
        path=code_file.path,
        language=code_file.language,
        symbol_name=target_symbol[0] if target_symbol else None,
        framework=generated.framework,
        suggested_test_path=generated.suggested_test_path,
        summary=generated.summary,
        detected_branches=[
            TestBranchPointSchema(
                line_number=b.line_number,
                branch_type=b.branch_type,
                condition=b.condition,
            )
            for b in generated.detected_branches
        ],
        mock_targets=generated.mock_targets,
        test_cases=[
            GeneratedTestCaseSchema(
                name=tc.name,
                category=tc.category,
                description=tc.description,
                covered_branch_line=tc.covered_branch_line,
            )
            for tc in generated.test_cases
        ],
        test_code=generated.test_code,
        syntax_valid=generated.syntax_valid,
        syntax_warning=generated.syntax_warning,
        execution_notice=(
            "Safe mode: Review and edit generated tests below, then copy or download to run locally. "
            "AI-generated code is never auto-executed on the server."
        ),
    )


@router.post(
    "/investigate-bug",
    response_model=BugInvestigationResponse,
    dependencies=[Depends(rate_limit("ai:bug_investigate", max_requests=20, window_seconds=60, per_user=True))],
)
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
    except LLMError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not embed error context. Check your Gemini API key or quota.",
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


@router.post("/blast-radius", response_model=BlastRadiusResponse)
def calculate_blast_radius_endpoint(
    repo_id: uuid.UUID,
    payload: BlastRadiusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BlastRadiusResponse:
    """Calculate direct and transitive downstream impact for changed file paths."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before computing blast radius",
        )

    files, edges = _load_repo_files_and_edges(repo.id, db)
    inputs = [
        BlastRadiusFileInput(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            hotspot_score=f.hotspot_score,
        )
        for f in files
    ]
    report = compute_blast_radius(payload.changed_paths, inputs, edges)
    return _to_blast_radius_response(report)


@router.post(
    "/analyze-pr",
    response_model=PRAnalysisResponse,
    dependencies=[Depends(rate_limit("ai:analyze_pr", max_requests=20, window_seconds=60, per_user=True))],
)
def analyze_pull_request_endpoint(
    repo_id: uuid.UUID,
    payload: AnalyzePRRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PRAnalysisResponse:
    """Fetch a GitHub PR, compute its dependency blast radius, and run AI PR review."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before analyzing pull requests",
        )

    try:
        owner, repo_name, pr_number = parse_pr_reference(
            repo.github_url, payload.pr_input
        )
    except PRInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    try:
        pr_snapshot = fetch_github_pull_request(owner, repo_name, pr_number)
    except GitHubPRError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    files, edges = _load_repo_files_and_edges(repo.id, db)
    inputs = [
        BlastRadiusFileInput(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            hotspot_score=f.hotspot_score,
        )
        for f in files
    ]
    changed_paths = [f.filename for f in pr_snapshot.changed_files]
    blast_report = compute_blast_radius(changed_paths, inputs, edges)

    symbol_rows = list(
        db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.repo_id == repo.id)
            .order_by(CodeSymbol.start_line.asc())
        ).all()
    )
    symbols_by_file_id: dict[uuid.UUID, list[IndexedSymbolRef]] = {}
    for sym in symbol_rows:
        symbols_by_file_id.setdefault(sym.file_id, []).append(
            IndexedSymbolRef(
                name=sym.name,
                symbol_type=sym.symbol_type,
                start_line=sym.start_line,
                end_line=sym.end_line,
            )
        )

    risk_report = compute_pr_risk_report(
        changed_files=[
            PRChangedFileMetricInput(
                filename=f.filename,
                status=f.status,
                additions=f.additions,
                deletions=f.deletions,
                patch=f.patch,
            )
            for f in pr_snapshot.changed_files
        ],
        repo_files=[
            PRRiskFileInput(
                file_id=str(f.id),
                path=f.path,
                language=f.language,
                loc=f.loc,
                branch_count=f.branch_count,
                in_degree=f.in_degree,
                out_degree=f.out_degree,
                hotspot_score=f.hotspot_score,
                symbols=symbols_by_file_id.get(f.id, ()),
            )
            for f in files
        ],
        dependency_edges=edges,
        blast_radius=blast_report,
    )

    try:
        ai_review = review_pull_request(
            pr_snapshot=pr_snapshot,
            blast_radius=blast_report,
            indexed_paths=[f.path for f in files],
            risk_report=risk_report,
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    return PRAnalysisResponse(
        repo_id=repo.id,
        pr_number=pr_snapshot.pr_number,
        title=pr_snapshot.title,
        author=pr_snapshot.author,
        state=pr_snapshot.state,
        html_url=pr_snapshot.html_url,
        base_branch=pr_snapshot.base_branch,
        head_branch=pr_snapshot.head_branch,
        changed_files=[
            PRChangedFileItem(
                filename=f.filename,
                status=f.status,
                additions=f.additions,
                deletions=f.deletions,
                patch=f.patch,
                touched_symbols=risk_report.touched_symbols_by_file.get(f.filename, []),
            )
            for f in pr_snapshot.changed_files
        ],
        blast_radius=_to_blast_radius_response(blast_report),
        risk_intelligence=PRRiskScorecard(
            risk_score=risk_report.risk_score,
            risk_level=risk_report.risk_level,
            methodology_note=risk_report.methodology_note,
            factors=[
                PRRiskFactorItem(
                    key=factor.key,
                    label=factor.label,
                    score=factor.score,
                    max_score=factor.max_score,
                    summary=factor.summary,
                )
                for factor in risk_report.factors
            ],
            missing_test_coverage_files=risk_report.missing_test_coverage_files,
            risky_modifications=[
                RiskyModificationItemSchema(
                    file_path=item.file_path,
                    touched_symbols=item.touched_symbols,
                    additions=item.additions,
                    deletions=item.deletions,
                    hotspot_score=item.hotspot_score,
                    in_degree=item.in_degree,
                    is_tested=item.is_tested,
                    flags=item.flags,
                )
                for item in risk_report.risky_modifications
            ],
            recommended_tests=[
                RecommendedTestItemSchema(
                    target_path=item.target_path,
                    action=item.action,
                    reason=item.reason,
                )
                for item in risk_report.recommended_tests
            ],
        ),
        ai_review=PRReviewSummaryItem(
            summary=ai_review.summary,
            overall_risk=ai_review.overall_risk,
            review_comments=[
                PRReviewCommentItem(
                    file_path=c.file_path,
                    severity=c.severity,
                    title=c.title,
                    comment=c.comment,
                    suggestion=c.suggestion,
                )
                for c in ai_review.review_comments
            ],
            recommended_checks=ai_review.recommended_checks,
        ),
    )
