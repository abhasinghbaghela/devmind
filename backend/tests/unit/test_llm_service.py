from types import SimpleNamespace

import pytest

from app.services.llm_service import LLMError, stream_rag_answer


def test_stream_rag_answer_yields_tokens_and_passes_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Streams non-empty text chunks and passes system_instruction + temperature=0.2."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    captured: dict[str, object] = {}

    class FakeModels:
        def generate_content_stream(self, model: str, contents: str, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["system_instruction"] = config.system_instruction
            captured["temperature"] = config.temperature
            return iter([
                SimpleNamespace(text="Hello "),
                SimpleNamespace(text=None),
                SimpleNamespace(text="world!"),
            ])

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.llm_service.genai.Client", FakeClient)

    tokens = list(stream_rag_answer("Be grounded.", "Explain backward"))

    assert tokens == ["Hello ", "world!"]
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert captured["system_instruction"] == "Be grounded."
    assert captured["temperature"] == 0.2


def test_stream_rag_answer_raises_llm_error_when_key_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Raises LLMError cleanly when GEMINI_API_KEY is not configured."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        list(stream_rag_answer("sys", "usr"))
