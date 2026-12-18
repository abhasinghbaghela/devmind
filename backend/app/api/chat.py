import json
import uuid
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.api.repositories import get_owned_repository
from app.core.rate_limit import rate_limit
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.repository import Repository
from app.models.user import User
from app.schemas.chat import (
    ConversationCreate,
    ConversationResponse,
    MessageCreateRequest,
    MessageResponse,
)
from app.services.embedding_service import EmbeddingError
from app.services.llm_service import LLMError, stream_rag_answer
from app.services.rag_service import (
    MAX_HISTORY_TURNS,
    load_repo_file_bounds,
    prepare_rag_context,
    verify_citations,
)

router = APIRouter(prefix="/api", tags=["chat"])


def _get_owned_conversation(
    conv_id: uuid.UUID,
    current_user: User,
    db: Session,
) -> Conversation:
    """Fetch a conversation only if it belongs to the authenticated user."""
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conv_id,
            Conversation.user_id == current_user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    return conv


def _sse_event(event_name: str, data: Any) -> str:
    """Format one Server-Sent Event frame."""
    return f"event: {event_name}\ndata: {json.dumps(data)}\n\n"


@router.post(
    "/repositories/{repo_id}/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    repo_id: uuid.UUID,
    payload: ConversationCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Conversation:
    """Start a new Q&A conversation thread for an analyzed repository."""
    repo = get_owned_repository(repo_id, current_user, db)
    if repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before starting a chat",
        )

    raw_title = payload.title.strip() if payload and payload.title else ""
    title = raw_title or "New Conversation"

    conv = Conversation(
        repo_id=repo.id,
        user_id=current_user.id,
        title=title,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get(
    "/repositories/{repo_id}/conversations",
    response_model=list[ConversationResponse],
)
def list_conversations(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Conversation]:
    """List conversations for a repository owned by the authenticated user."""
    repo = get_owned_repository(repo_id, current_user, db)
    statement = (
        select(Conversation)
        .where(
            Conversation.repo_id == repo.id,
            Conversation.user_id == current_user.id,
        )
        .order_by(Conversation.created_at.desc())
    )
    return list(db.scalars(statement).all())


@router.delete("/conversations/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conv_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a conversation owned by the authenticated user."""
    conv = _get_owned_conversation(conv_id, current_user, db)
    db.delete(conv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/conversations/{conv_id}/messages",
    response_model=list[MessageResponse],
)
def list_messages(
    conv_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Message]:
    """Return ordered chat messages for a conversation owned by the current user."""
    conv = _get_owned_conversation(conv_id, current_user, db)
    statement = (
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
    )
    return list(db.scalars(statement).all())


@router.post(
    "/conversations/{conv_id}/messages",
    dependencies=[Depends(rate_limit("ai:chat", max_requests=25, window_seconds=60, per_user=True))],
)
def send_message_stream(
    conv_id: uuid.UUID,
    payload: MessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Run hybrid RAG retrieval, stream Gemini tokens via SSE, and save verified citations."""
    conv = _get_owned_conversation(conv_id, current_user, db)
    repo = db.get(Repository, conv.repo_id)
    if repo is None or repo.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository must be analyzed before asking questions",
        )

    recent_messages = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.desc())
            .limit(MAX_HISTORY_TURNS)
        ).all()
    )
    history = [(msg.role, msg.content) for msg in reversed(recent_messages)]

    try:
        bundle = prepare_rag_context(
            repo=repo,
            question=payload.content,
            db=db,
            history=history,
        )
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not embed question. Check your Gemini API key or quota.",
        ) from exc

    file_bounds = load_repo_file_bounds(repo.id, db)

    # Save the user's question before opening the SSE stream
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.content,
    )
    db.add(user_msg)
    if conv.title == "New Conversation":
        conv.title = payload.content[:80]
    db.commit()

    def event_stream() -> Iterator[str]:
        retrieved_payload = [
            {
                "file_id": src.file_id,
                "file_path": src.file_path,
                "start_line": src.start_line,
                "end_line": src.end_line,
                "symbol_name": src.symbol_name,
                "verified": True,
            }
            for src in bundle.retrieved_sources
        ]
        yield _sse_event("sources", retrieved_payload)

        collected_tokens: list[str] = []
        try:
            for token in stream_rag_answer(bundle.system_prompt, bundle.user_prompt):
                collected_tokens.append(token)
                yield _sse_event("token", {"text": token})
        except LLMError as exc:
            yield _sse_event("error", {"detail": str(exc)})
            return

        full_answer = "".join(collected_tokens).strip()
        if not full_answer:
            full_answer = "I could not generate an answer from the retrieved context."

        verified_citations = verify_citations(
            full_answer,
            bundle.retrieved_sources,
            file_bounds,
        )

        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=full_answer,
            citations_json=verified_citations,
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)

        yield _sse_event(
            "done",
            {
                "message_id": str(assistant_msg.id),
                "citations": verified_citations,
            },
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
