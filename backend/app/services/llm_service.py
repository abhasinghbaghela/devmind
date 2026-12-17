from collections.abc import Iterator

from google import genai
from google.genai import types

from app.core.config import get_gemini_api_key, get_gemini_chat_model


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
