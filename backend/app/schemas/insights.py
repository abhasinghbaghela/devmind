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


class GenerateTestsRequest(BaseModel):
    """Optional parameters scoping AST-guided unit test generation."""

    symbol_id: uuid.UUID | None = None
    focus: str | None = Field(default=None, max_length=300)


class TestBranchPointSchema(BaseModel):
    """Decision branch condition detected by Tree-sitter AST analysis."""

    line_number: int
    branch_type: str
    condition: str


class GeneratedTestCaseSchema(BaseModel):
    """Single unit test case candidate covering normal, boundary, edge, or error behavior."""

    name: str
    category: Literal["normal", "boundary", "edge", "error"] | str
    description: str
    covered_branch_line: int | None = None


class GeneratedTestsResponse(BaseModel):
    """AST-guided, statically syntax-checked unit test candidates (never auto-executed)."""

    file_id: str
    path: str
    language: str
    symbol_name: str | None
    framework: str
    suggested_test_path: str
    summary: str
    detected_branches: list[TestBranchPointSchema]
    mock_targets: list[str]
    test_cases: list[GeneratedTestCaseSchema]
    test_code: str
    syntax_valid: bool
    syntax_warning: str | None = None
    execution_notice: str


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


class BlastRadiusRequest(BaseModel):
    """Input list of changed file paths to simulate downstream impact."""

    changed_paths: list[str] = Field(min_length=1, max_length=50)


class ImpactedFileItem(BaseModel):
    """Downstream dependent file reached by reverse-dependency BFS."""

    file_id: str
    path: str
    language: str
    hotspot_score: float
    hop_distance: int
    via_path: str


class BlastRadiusResponse(BaseModel):
    """Reverse-dependency impact summary for one or more changed files."""

    changed_files: list[str]
    unmatched_paths: list[str]
    direct_impacted: list[ImpactedFileItem]
    transitive_impacted: list[ImpactedFileItem]
    impacted_tests: list[str]
    affected_hotspots: list[ImpactedFileItem]
    total_impacted_files: int
    risk_level: str
    risk_reasons: list[str]


class AnalyzePRRequest(BaseModel):
    """Pull request number or GitHub PR URL to fetch and analyze."""

    pr_input: str = Field(min_length=1, max_length=500)


class PRChangedFileItem(BaseModel):
    """Summary of one file modified in a GitHub Pull Request."""

    filename: str
    status: str
    additions: int
    deletions: int
    patch: str | None = None
    touched_symbols: list[str] = Field(default_factory=list)


class PRRiskFactorItem(BaseModel):
    """Single deterministic risk component contributing to PR change risk."""

    key: str
    label: str
    score: float
    max_score: float
    summary: str


class RiskyModificationItemSchema(BaseModel):
    """Changed source file annotated with touched AST symbols and risk flags."""

    file_path: str
    touched_symbols: list[str]
    additions: int
    deletions: int
    hotspot_score: float
    in_degree: int
    is_tested: bool
    flags: list[str]


class RecommendedTestItemSchema(BaseModel):
    """Actionable test run or new test target suggested for a PR."""

    target_path: str
    action: Literal["re_run", "add_test"] | str
    reason: str


class PRRiskScorecard(BaseModel):
    """Transparent heuristic PR risk score, factor breakdown, and test recommendations."""

    risk_score: float
    risk_level: Literal["low", "medium", "high"] | str
    methodology_note: str
    factors: list[PRRiskFactorItem]
    missing_test_coverage_files: list[str]
    risky_modifications: list[RiskyModificationItemSchema]
    recommended_tests: list[RecommendedTestItemSchema]


class PRReviewCommentItem(BaseModel):
    """AI review comment anchored to a verified PR file."""

    file_path: str
    severity: Literal["high", "medium", "low"]
    title: str
    comment: str
    suggestion: str


class PRReviewSummaryItem(BaseModel):
    """AI Pull Request review output combined with recommended verification checks."""

    summary: str
    overall_risk: Literal["low", "medium", "high"]
    review_comments: list[PRReviewCommentItem]
    recommended_checks: list[str]


class PRAnalysisResponse(BaseModel):
    """Complete Pull Request diff, BFS blast radius, and AI review report."""

    repo_id: uuid.UUID
    pr_number: int
    title: str
    author: str
    state: str
    html_url: str
    base_branch: str
    head_branch: str
    changed_files: list[PRChangedFileItem]
    blast_radius: BlastRadiusResponse
    risk_intelligence: PRRiskScorecard
    ai_review: PRReviewSummaryItem
