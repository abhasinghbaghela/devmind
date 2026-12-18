from collections.abc import Iterator
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.core.config import get_gemini_api_key, get_gemini_chat_model

TModel = TypeVar("TModel", bound=BaseModel)


FALLBACK_CHAT_MODELS = (
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
)


class LLMError(RuntimeError):
    """Raised when streaming or generating an answer from the LLM fails."""


def _get_candidate_models() -> list[str]:
    primary = get_gemini_chat_model()
    return list(dict.fromkeys([primary, *FALLBACK_CHAT_MODELS]))


def _is_retryable_model_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in (
            "503",
            "429",
            "404",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "NOT_FOUND",
            "HIGH DEMAND",
        )
    )


def stream_rag_answer(
    system_prompt: str,
    user_prompt: str,
) -> Iterator[str]:
    """Stream text tokens from Gemini for a grounded RAG prompt with model fallback."""
    try:
        client = genai.Client(api_key=get_gemini_api_key())
    except RuntimeError as exc:
        raise LLMError(str(exc)) from exc

    candidates = _get_candidate_models()
    last_exc: Exception | None = None

    for idx, model_name in enumerate(candidates):
        yielded_any = False
        try:
            stream = client.models.generate_content_stream(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                ),
            )
            for chunk in stream:
                text = getattr(chunk, "text", None)
                if text:
                    yielded_any = True
                    yield text
            return
        except Exception as exc:
            last_exc = exc
            if (
                yielded_any
                or idx == len(candidates) - 1
                or not _is_retryable_model_error(exc)
            ):
                raise LLMError(f"Gemini generation failed: {exc}") from exc

    raise LLMError(f"Gemini generation failed: {last_exc}")


def generate_structured_json(
    system_prompt: str,
    user_prompt: str,
    response_schema: type[TModel],
) -> TModel:
    """Generate a validated Pydantic JSON response from Gemini with model fallback."""
    try:
        client = genai.Client(api_key=get_gemini_api_key())
    except RuntimeError as exc:
        raise LLMError(str(exc)) from exc

    candidates = _get_candidate_models()
    response = None
    last_exc: Exception | None = None

    for idx, model_name in enumerate(candidates):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )
            break
        except Exception as exc:
            last_exc = exc
            if idx == len(candidates) - 1 or not _is_retryable_model_error(exc):
                raise LLMError(f"Gemini generation failed: {exc}") from exc

    if response is None:
        raise LLMError(f"Gemini generation failed: {last_exc}")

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
