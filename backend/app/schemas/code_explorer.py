import uuid

from pydantic import BaseModel, ConfigDict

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
    """Summary returned after cloning and parsing a repository."""

    repository: RepositoryResponse
    files_indexed: int
    symbols_indexed: int
