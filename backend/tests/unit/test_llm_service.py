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


def test_http_retry_options_and_distinct_error_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sets fast SDK retry options and classifies 429, 503, and credential errors distinctly."""
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key-should-never-leak")
    captured_configs: list[object] = []

    class FakeModels:
        def __init__(self, exc: Exception) -> None:
            self._exc = exc

        def generate_content(self, model: str, contents: str, config):
            captured_configs.append(config)
            raise self._exc

    def make_client(exc: Exception):
        class _Client:
            def __init__(self, api_key: str) -> None:
                self.models = FakeModels(exc)

        return _Client

    # 429 across all models -> rate_limited (429)
    monkeypatch.setattr(
        "app.services.llm_service.genai.Client",
        make_client(RuntimeError("429 RESOURCE_EXHAUSTED")),
    )
    with pytest.raises(LLMError) as err_429:
        generate_structured_json("sys", "usr", _DummyOutput)
    assert err_429.value.error_kind == "rate_limited"
    assert err_429.value.status_code == 429
    assert captured_configs[0].http_options.retry_options.attempts == 2
    assert 503 not in captured_configs[0].http_options.retry_options.http_status_codes

    # 503 across all models -> unavailable (503)
    monkeypatch.setattr(
        "app.services.llm_service.genai.Client",
        make_client(RuntimeError("503 UNAVAILABLE")),
    )
    with pytest.raises(LLMError) as err_503:
        generate_structured_json("sys", "usr", _DummyOutput)
    assert err_503.value.error_kind == "unavailable"
    assert err_503.value.status_code == 503

    # Invalid API key fails fast without leaking key
    monkeypatch.setattr(
        "app.services.llm_service.genai.Client",
        make_client(RuntimeError("400 API_KEY_INVALID: secret-key-should-never-leak")),
    )
    with pytest.raises(LLMError) as err_auth:
        generate_structured_json("sys", "usr", _DummyOutput)
    assert err_auth.value.error_kind == "auth_error"
    assert "secret-key-should-never-leak" not in str(err_auth.value)
