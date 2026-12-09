"""Tests for backend/pipeline/llm.py.

All tests mock the underlying SDK clients — no network calls are made.

Covered cases:
1. Default provider is "ollama" when LLM_PROVIDER is unset.
2. provider_info returns correct provider/model for ollama and watsonx.
3. Ollama: chat is called with format= and num_ctx when json_schema is given.
4. Ollama: chat is called without format= when json_schema is None.
5. Ollama: ResponseError → ModelUnreachableError.
6. Ollama: connection error → ModelUnreachableError.
7. watsonx: missing WATSONX_API_KEY → ModelUnreachableError.
8. watsonx: missing WATSONX_PROJECT_ID → ModelUnreachableError.
9. watsonx: auth error from SDK → ModelUnreachableError.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_ollama_response(content: str) -> SimpleNamespace:
    """Create a minimal object that looks like an ollama chat response."""
    return SimpleNamespace(message=SimpleNamespace(content=content))


# ---------------------------------------------------------------------------
# Provider selection
# ---------------------------------------------------------------------------


def test_default_provider_is_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    # Re-import to pick up the env change via _provider()
    from pipeline import llm

    assert llm._provider() == "ollama"


def test_provider_info_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "my-model")
    from pipeline import llm

    info = llm.provider_info()
    assert info["provider"] == "ollama"
    assert info["model"] == "my-model"


def test_provider_info_watsonx(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.delenv("WATSONX_MODEL", raising=False)
    from pipeline import llm

    info = llm.provider_info()
    assert info["provider"] == "watsonx"
    assert info["model"] == "ibm/granite-4-h-small"


def test_provider_info_watsonx_model_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.setenv("WATSONX_MODEL", "ibm/some-other-granite")
    from pipeline import llm

    assert llm.provider_info()["model"] == "ibm/some-other-granite"


# ---------------------------------------------------------------------------
# Ollama: format and num_ctx
# ---------------------------------------------------------------------------


def test_ollama_chat_with_json_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    """When json_schema is given, format= is passed to client.chat."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "granite3.3:8b")
    monkeypatch.setenv("OLLAMA_NUM_CTX", "4096")

    mock_client = MagicMock()
    mock_client.chat.return_value = _make_ollama_response('{"stations": []}')

    schema = {"type": "object", "properties": {"stations": {"type": "array"}}}

    with patch("ollama.Client", return_value=mock_client):
        from pipeline import llm

        result = llm.generate("test prompt", system="sys", json_schema=schema)

    assert result == '{"stations": []}'
    call_kwargs = mock_client.chat.call_args.kwargs
    assert call_kwargs["format"] == schema
    assert call_kwargs["options"]["num_ctx"] == 4096
    assert call_kwargs["options"]["temperature"] == 0


def test_ollama_chat_without_json_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    """When json_schema is None, format= is NOT passed."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    mock_client = MagicMock()
    mock_client.chat.return_value = _make_ollama_response("plain text answer")

    with patch("ollama.Client", return_value=mock_client):
        from pipeline import llm

        result = llm.generate("test prompt")

    assert result == "plain text answer"
    call_kwargs = mock_client.chat.call_args.kwargs
    assert "format" not in call_kwargs


def test_ollama_system_message_included(monkeypatch: pytest.MonkeyPatch) -> None:
    """System message is prepended when provided."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    mock_client = MagicMock()
    mock_client.chat.return_value = _make_ollama_response("ok")

    with patch("ollama.Client", return_value=mock_client):
        from pipeline import llm

        llm.generate("user msg", system="system msg")

    messages = mock_client.chat.call_args.kwargs["messages"]
    assert messages[0]["role"] == "system"
    assert messages[0]["content"] == "system msg"
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "user msg"


# ---------------------------------------------------------------------------
# Ollama: unreachable errors become ModelUnreachableError
# ---------------------------------------------------------------------------


def test_ollama_response_error_becomes_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """ollama.ResponseError is wrapped in ModelUnreachableError."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    import ollama as ollama_mod

    mock_client = MagicMock()
    mock_client.chat.side_effect = ollama_mod.ResponseError("model not found")

    with patch("ollama.Client", return_value=mock_client):
        from pipeline.llm import ModelUnreachableError, generate

        with pytest.raises(ModelUnreachableError, match="Ollama API error"):
            generate("hello")


def test_ollama_connection_error_becomes_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Connection-related exceptions are wrapped in ModelUnreachableError."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    mock_client = MagicMock()
    mock_client.chat.side_effect = ConnectionRefusedError("connection refused")

    with patch("ollama.Client", return_value=mock_client):
        from pipeline.llm import ModelUnreachableError, generate

        with pytest.raises(ModelUnreachableError, match="Cannot reach Ollama"):
            generate("hello")


# ---------------------------------------------------------------------------
# watsonx: credential errors become ModelUnreachableError
# ---------------------------------------------------------------------------


def test_watsonx_missing_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.delenv("WATSONX_API_KEY", raising=False)
    monkeypatch.setenv("WATSONX_PROJECT_ID", "proj123")

    from pipeline.llm import ModelUnreachableError, generate

    with pytest.raises(ModelUnreachableError, match="WATSONX_API_KEY"):
        generate("hello")


def test_watsonx_missing_project_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.setenv("WATSONX_API_KEY", "fake-key")
    monkeypatch.delenv("WATSONX_PROJECT_ID", raising=False)

    from pipeline.llm import ModelUnreachableError, generate

    with pytest.raises(ModelUnreachableError, match="WATSONX_PROJECT_ID"):
        generate("hello")


def test_watsonx_auth_error_becomes_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    """An exception with 'unauthorized' in the message → ModelUnreachableError."""
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.setenv("WATSONX_API_KEY", "bad-key")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "proj123")

    mock_model = MagicMock()
    mock_model.generate_text.side_effect = RuntimeError("401 Unauthorized: invalid api key")

    with (
        patch("ibm_watsonx_ai.APIClient"),
        patch("ibm_watsonx_ai.foundation_models.ModelInference", return_value=mock_model),
    ):
        from pipeline.llm import ModelUnreachableError, generate

        with pytest.raises(ModelUnreachableError, match="watsonx error"):
            generate("hello")
