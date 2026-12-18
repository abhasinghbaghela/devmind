from collections.abc import Iterator
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import get_gemini_api_key, get_gemini_chat_model

TModel = TypeVar("TModel", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when streaming or generating an answer from the LLM fails."""


def stream_rag_answer(
    system_prompt: str,
    user_prompt: str,
) -> Iterator[str]:
    """Stream text tokens from Gemini for a grounded RAG prompt."""
    try:
        client = genai.Client(api_key=get_gemini_api_key())
    except RuntimeError as exc:
        raise LLMError(str(exc)) from exc

    try:
        stream = client.models.generate_content_stream(
            model=get_gemini_chat_model(),
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
            ),
        )
        for chunk in stream:
            text = getattr(chunk, "text", None)
            if text:
                yield text
    except Exception as exc:
        raise LLMError(f"Gemini generation failed: {exc}") from exc


def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    response_schema: type[TModel],
) -> TModel:
    """Generate a validated Pydantic JSON response from Gemini."""
    try:
        client = genai.Client(api_key=get_gemini_api_key())
    except RuntimeError as exc:
        raise LLMError(str(exc)) from exc

    try:
        response = client.models.generate_content(
            model=get_gemini_chat_model(),
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=response_schema,
            ),
        )
    except Exception as exc:
        raise LLMError(f"Gemini generation failed: {exc}") from exc

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, response_schema):
        return parsed

    raw_text = (getattr(response, "text", None) or "").strip()
    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw_text = "\n".join(lines).strip()

    if not raw_text:
        raise LLMError("Gemini returned an empty structured response")

    try:
        return response_schema.model_validate_json(raw_text)
    except ValidationError as exc:
        raise LLMError(f"Gemini returned invalid structured JSON: {exc}") from exc
