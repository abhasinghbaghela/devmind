import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.repository import RepositoryResponse


class CodeSymbolResponse(BaseModel):
    """AST symbol extracted from a source file."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    symbol_type: str
    start_line: int
    end_line: int


class CodeFileSummary(BaseModel):
    """Lightweight file metadata used to render the repository file tree."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    path: str
    language: str
    loc: int


class CodeFileDetail(CodeFileSummary):
    """Full source content and AST symbol outline for one selected file."""

    repo_id: uuid.UUID
    content: str
    symbols: list[CodeSymbolResponse]


class AnalyzeResponse(BaseModel):
    """Summary returned after cloning, parsing, and embedding a repository."""

    repository: RepositoryResponse
    files_indexed: int
    symbols_indexed: int
    chunks_indexed: int = 0


class IngestionJobResponse(BaseModel):
    """Status snapshot for an asynchronous repository analysis job."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    status: str
    current_step: str
    progress_pct: int
    files_indexed: int
    symbols_indexed: int
    chunks_indexed: int
    error_message: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class SearchRequest(BaseModel):
    """Natural-language or identifier search query scoped to a repository."""

    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=8, ge=1, le=20)

    @field_validator("query")
    @classmethod
    def strip_non_empty_query(cls, value: str) -> str:
        """Reject whitespace-only search queries."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Search query cannot be empty")
        return cleaned


class SearchResultItem(BaseModel):
    """Ranked code chunk returned by hybrid semantic + keyword search."""

    id: uuid.UUID
    file_id: uuid.UUID
    file_path: str
    language: str
    symbol_name: str | None
    chunk_type: str
    start_line: int
    end_line: int
    content: str
    score: float
    match_type: str


class SearchResponse(BaseModel):
    """Ranked list of matching code chunks for a query."""

    query: str
    results: list[SearchResultItem]
