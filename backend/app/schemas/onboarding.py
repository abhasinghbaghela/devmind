import uuid

from pydantic import BaseModel


class EntryPointSchema(BaseModel):
    """Detected repository application entry point."""

    file_id: str
    path: str
    language: str
    kind: str
    reason: str


class ImportantModuleSchema(BaseModel):
    """Key architectural module highlighted for new contributors."""

    file_id: str
    path: str
    language: str
    loc: int
    in_degree: int
    out_degree: int
    depth: int
    hotspot_score: float
    role_summary: str


class EnvVarReferenceSchema(BaseModel):
    """Environment variable identifier referenced in source code (names only, no secret values)."""

    name: str
    locations: list[str]


class ReadingPathStepSchema(BaseModel):
    """Ordered contributor reading step."""

    step_number: int
    file_id: str
    path: str
    stage: str
    reason: str
    depth: int


class OnboardingBlueprintResponse(BaseModel):
    """Deterministic developer onboarding guide built from AST, dependencies, and code patterns."""

    repo_id: uuid.UUID
    repo_name: str
    default_branch: str | None
    detected_stack: list[str]
    entry_points: list[EntryPointSchema]
    important_modules: list[ImportantModuleSchema]
    env_vars: list[EnvVarReferenceSchema]
    env_security_note: str
    reading_path: list[ReadingPathStepSchema]
    setup_steps: list[str]
    starter_questions: list[str]


class ExecutionFlowStepSchema(BaseModel):
    """AI-explained execution flow step verified against an indexed repository file."""

    title: str
    description: str
    file_id: str
    file_path: str
    symbol_name: str | None = None


class OnboardingCitationSchema(BaseModel):
    """Line-verified source citation for onboarding claims."""

    file_id: str
    file_path: str
    start_line: int
    end_line: int
    reason: str


class OnboardingWalkthroughResponse(BaseModel):
    """Structured, citation-verified AI onboarding walkthrough."""

    repo_id: uuid.UUID
    overview: str
    execution_flow_steps: list[ExecutionFlowStepSchema]
    run_and_config_notes: list[str]
    citations: list[OnboardingCitationSchema]
