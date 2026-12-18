from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.services.llm_service import LLMError, generate_structured_json, stream_rag_answer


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


class _DummyOutput(BaseModel):
    label: str
    score: int


def test_generate_structured_json_uses_parsed_or_json_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Validates structured JSON responses and rejects invalid payloads cleanly."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    class FakeModels:
        def generate_content(self, model: str, contents: str, config):
            assert config.response_mime_type == "application/json"
            assert config.response_schema is _DummyOutput
            return SimpleNamespace(
                parsed=None,
                text='```json\n{"label": "ok", "score": 7}\n```',
            )

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.llm_service.genai.Client", FakeClient)

    result = generate_structured_json("sys", "usr", _DummyOutput)
    assert result == _DummyOutput(label="ok", score=7)


def test_generate_structured_json_raises_on_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Raises LLMError if Gemini returns malformed JSON."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    class FakeModels:
        def generate_content(self, model: str, contents: str, config):
            return SimpleNamespace(parsed=None, text="not-json")

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.llm_service.genai.Client", FakeClient)

    with pytest.raises(LLMError, match="invalid structured JSON"):
        generate_structured_json("sys", "usr", _DummyOutput)


def test_falls_back_to_secondary_model_on_503_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Falls back to secondary Gemini Flash models when the primary model returns 503."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    tried_models: list[str] = []

    class FakeModels:
        def generate_content(self, model: str, contents: str, config):
            tried_models.append(model)
            if model == "gemini-3.5-flash-lite":
                raise RuntimeError("503 UNAVAILABLE: high demand")
            return SimpleNamespace(
                parsed=_DummyOutput(label="fallback-ok", score=9),
                text="",
            )

        def generate_content_stream(self, model: str, contents: str, config):
            tried_models.append(f"stream:{model}")
            if model == "gemini-3.5-flash-lite":
                raise RuntimeError("503 UNAVAILABLE: high demand")
            return iter([SimpleNamespace(text="Fallback stream works")])

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr("app.services.llm_service.genai.Client", FakeClient)

    structured = generate_structured_json("sys", "usr", _DummyOutput)
    assert structured == _DummyOutput(label="fallback-ok", score=9)
    assert tried_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]

    tokens = list(stream_rag_answer("sys", "usr"))
    assert tokens == ["Fallback stream works"]
    assert tried_models[-2:] == ["stream:gemini-3.5-flash-lite", "stream:gemini-3.5-flash"]
