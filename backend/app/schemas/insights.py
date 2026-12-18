import uuid
from typing import Literal

from pydantic import BaseModel, Field


class CoveredFileItem(BaseModel):
    """A source file linked to one or more detected test files."""

    file_id: str
    path: str
    language: str
    loc: int
    hotspot_score: float
    matched_tests: list[str]
    match_reasons: list[str]


class UntestedHotspotItem(BaseModel):
    """A source file without detected tests, ranked by hotspot risk."""

    file_id: str
    path: str
    language: str
    loc: int
    branch_count: int
    in_degree: int
    hotspot_score: float
    reasons: list[str]


class CoverageInsightsResponse(BaseModel):
    """Static test coverage summary and untested high-risk files for a repository."""

    repo_id: uuid.UUID
    repo_name: str
    total_source_files: int
    total_test_files: int
    tested_source_files: int
    untested_source_files: int
    coverage_ratio_pct: float
    test_files: list[str]
    covered_files: list[CoveredFileItem]
    untested_hotspots: list[UntestedHotspotItem]


class ReviewFileRequest(BaseModel):
    """Optional parameters scoping an AI code review request."""

    symbol_id: uuid.UUID | None = None
    focus: str | None = Field(default=None, max_length=300)


class ReviewFindingItem(BaseModel):
    """Verified line-referenced finding from an AI code review."""

    severity: Literal["high", "medium", "low"]
    category: Literal["bug", "security", "performance", "maintainability"]
    title: str
    start_line: int
    end_line: int
    explanation: str
    suggestion: str


class CodeReviewResponse(BaseModel):
    """Structured AI code review summary and line-verified findings."""

    file_id: str
    path: str
    language: str
    loc: int
    hotspot_score: float
    symbol_name: str | None
    summary: str
    findings: list[ReviewFindingItem]


class BugInvestigationRequest(BaseModel):
    """Input payload containing an error message or stack trace to investigate."""

    error_text: str = Field(min_length=3, max_length=6000)
    file_path: str | None = Field(default=None, max_length=1000)


class SuspectLocationItem(BaseModel):
    """Repository-verified source location implicated in a bug investigation."""

    file_id: str
    file_path: str
    start_line: int
    end_line: int
    reason: str


class BugInvestigationResponse(BaseModel):
    """Structured root-cause hypothesis and verified suspect files for an error."""

    repo_id: uuid.UUID
    matched_traceback_files: list[str]
    likely_root_cause: str
    confidence: Literal["high", "medium", "low"]
    suspect_locations: list[SuspectLocationItem]
    investigation_steps: list[str]
    suggested_fix: str
