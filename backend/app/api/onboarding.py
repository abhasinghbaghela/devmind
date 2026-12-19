import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.core.rate_limit import rate_limit
from app.models.code_file import CodeFile
from app.models.code_symbol import CodeSymbol
from app.models.file_dependency import FileDependency
from app.models.user import User
from app.schemas.onboarding import (
    EntryPointSchema,
    EnvVarReferenceSchema,
    ExecutionFlowStepSchema,
    ImportantModuleSchema,
    OnboardingBlueprintResponse,
    OnboardingCitationSchema,
    OnboardingWalkthroughResponse,
    ReadingPathStepSchema,
)
from app.services.llm_service import LLMError
from app.services.onboarding_service import (
    OnboardingFileInput,
    OnboardingSymbolRef,
    build_onboarding_blueprint,
    generate_ai_onboarding_walkthrough,
)

router = APIRouter(prefix="/api/repositories/{repo_id}/onboarding", tags=["onboarding"])


def _load_onboarding_inputs(
    repo_id: uuid.UUID,
    db: Session,
) -> tuple[list[OnboardingFileInput], list[tuple[str, str]]]:
    files = list(
        db.scalars(select(CodeFile).where(CodeFile.repo_id == repo_id)).all()
    )
    file_by_id = {f.id: f for f in files}
    dep_rows = list(
        db.scalars(
            select(FileDependency).where(FileDependency.repo_id == repo_id)
        ).all()
    )
    symbol_rows = list(
        db.scalars(
            select(CodeSymbol)
            .where(CodeSymbol.repo_id == repo_id)
            .order_by(CodeSymbol.start_line.asc())
        ).all()
    )

    symbols_by_file_id: dict[uuid.UUID, list[OnboardingSymbolRef]] = {}
    for sym in symbol_rows:
        symbols_by_file_id.setdefault(sym.file_id, []).append(
            OnboardingSymbolRef(
                name=sym.name,
                symbol_type=sym.symbol_type,
                start_line=sym.start_line,
                end_line=sym.end_line,
            )
        )

    inputs = [
        OnboardingFileInput(
            file_id=str(f.id),
            path=f.path,
            language=f.language,
            loc=f.loc,
            branch_count=f.branch_count,
            in_degree=f.in_degree,
            out_degree=f.out_degree,
            hotspot_score=f.hotspot_score,
            content=f.content,
            symbols=symbols_by_file_id.get(f.id, ()),
        )
        for f in files
    ]
    edges = [
        (file_by_id[dep.source_file_id].path, file_by_id[dep.target_file_id].path)
        for dep in dep_rows
        if dep.source_file_id in file_by_id and dep.target_file_id in file_by_id
    ]
    return inputs, edges


@router.get("", response_model=OnboardingBlueprintResponse)
def get_repository_onboarding(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OnboardingBlueprintResponse:
    """Return entry points, env variable names, key modules, setup steps, and a reading path."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before viewing onboarding guide",
        )

    inputs, edges = _load_onboarding_inputs(repo.id, db)
    blueprint = build_onboarding_blueprint(repo.name, inputs, edges)

    return OnboardingBlueprintResponse(
        repo_id=repo.id,
        repo_name=repo.name,
        default_branch=repo.default_branch,
        detected_stack=blueprint.detected_stack,
        entry_points=[
            EntryPointSchema(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                kind=item.kind,
                reason=item.reason,
            )
            for item in blueprint.entry_points
        ],
        important_modules=[
            ImportantModuleSchema(
                file_id=item.file_id,
                path=item.path,
                language=item.language,
                loc=item.loc,
                in_degree=item.in_degree,
                out_degree=item.out_degree,
                depth=item.depth,
                hotspot_score=item.hotspot_score,
                role_summary=item.role_summary,
            )
            for item in blueprint.important_modules
        ],
        env_vars=[
            EnvVarReferenceSchema(name=item.name, locations=item.locations)
            for item in blueprint.env_vars
        ],
        env_security_note=blueprint.env_security_note,
        reading_path=[
            ReadingPathStepSchema(
                step_number=step.step_number,
                file_id=step.file_id,
                path=step.path,
                stage=step.stage,
                reason=step.reason,
                depth=step.depth,
            )
            for step in blueprint.reading_path
        ],
        setup_steps=blueprint.setup_steps,
        starter_questions=blueprint.starter_questions,
    )


@router.post(
    "/guide",
    response_model=OnboardingWalkthroughResponse,
    dependencies=[Depends(rate_limit("ai:onboarding_guide", max_requests=15, window_seconds=60, per_user=True))],
)
def generate_onboarding_guide(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OnboardingWalkthroughResponse:
    """Generate a source-cited AI developer onboarding walkthrough for an analyzed repo."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before generating an onboarding guide",
        )

    inputs, edges = _load_onboarding_inputs(repo.id, db)
    blueprint = build_onboarding_blueprint(repo.name, inputs, edges)

    try:
        walkthrough = generate_ai_onboarding_walkthrough(
            repo_name=repo.name,
            blueprint=blueprint,
            files=inputs,
            dependency_edges=edges,
        )
    except LLMError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    return OnboardingWalkthroughResponse(
        repo_id=repo.id,
        overview=walkthrough.overview,
        execution_flow_steps=[
            ExecutionFlowStepSchema(
                title=step.title,
                description=step.description,
                file_id=step.file_id,
                file_path=step.file_path,
                symbol_name=step.symbol_name,
            )
            for step in walkthrough.execution_flow_steps
        ],
        run_and_config_notes=walkthrough.run_and_config_notes,
        citations=[
            OnboardingCitationSchema(
                file_id=cit.file_id,
                file_path=cit.file_path,
                start_line=cit.start_line,
                end_line=cit.end_line,
                reason=cit.reason,
            )
            for cit in walkthrough.citations
        ],
    )
