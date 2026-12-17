import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CitationItem(BaseModel):
    """Verified file and line-range citation attached to an assistant message."""

    file_id: str
    file_path: str
    start_line: int
    end_line: int
    symbol_name: str | None = None
    verified: bool = True


class ConversationCreate(BaseModel):
    """Optional title when starting a new codebase Q&A thread."""

    title: str | None = Field(default=None, max_length=255)


class ConversationResponse(BaseModel):
    """Public conversation metadata returned to the client."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repo_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    created_at: datetime


class MessageCreateRequest(BaseModel):
    """Incoming developer question sent to a conversation."""

    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        """Reject whitespace-only questions."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message content cannot be empty")
        return cleaned


class MessageResponse(BaseModel):
    """Single saved chat message (user prompt or grounded assistant reply)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    citations_json: list[CitationItem] | None = None
    created_at: datetime
