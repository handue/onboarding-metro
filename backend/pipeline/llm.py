"""LLM provider abstraction for the onboarding metro pipeline.

Public API
----------
generate(prompt, *, system=None, json_schema=None) -> str
    Call the active provider and return the model's text response.
    Provider is chosen by the ``LLM_PROVIDER`` environment variable
    (``"ollama"`` by default, ``"watsonx"`` for IBM watsonx.ai).

provider_info() -> {"provider": str, "model": str}
    Return the active provider name and model identifier.

ModelUnreachableError
    Raised when the model endpoint cannot be reached, authentication fails,
    a required credential is missing, or the requested model is not found.
    Callers can catch this to distinguish infrastructure problems from bad answers.

Environment variables (loaded from .env via python-dotenv)
----------------------------------------------------------
LLM_PROVIDER         ``ollama`` (default) or ``watsonx``

Ollama:
  OLLAMA_BASE_URL    default ``http://localhost:11434``
  OLLAMA_MODEL       default ``granite3.3:8b``
  OLLAMA_NUM_CTX     default ``8192``

watsonx:
  WATSONX_API_KEY    required
  WATSONX_PROJECT_ID required
  WATSONX_URL        default ``https://us-south.ml.cloud.ibm.com``
  WATSONX_MODEL      default ``ibm/granite-4-h-small`` (the Granite chat model watsonx serves
                     in us-south and eu-de; granite-3-3-8b-instruct has been withdrawn there)
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------


class ModelUnreachableError(RuntimeError):
    """The model endpoint could not be reached or authentication failed."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _provider() -> str:
    return os.environ.get("LLM_PROVIDER", "ollama").lower().strip()


_WATSONX_DEFAULT_MODEL = "ibm/granite-4-h-small"


def _watsonx_model() -> str:
    return os.environ.get("WATSONX_MODEL") or _WATSONX_DEFAULT_MODEL


def provider_info() -> dict[str, str]:
    """Return ``{"provider": ..., "model": ...}`` for the active provider."""
    p = _provider()
    if p == "watsonx":
        return {"provider": "watsonx", "model": _watsonx_model()}
    # Default: ollama
    model = os.environ.get("OLLAMA_MODEL", "granite3.3:8b")
    return {"provider": "ollama", "model": model}


# ---------------------------------------------------------------------------
# Ollama provider
# ---------------------------------------------------------------------------


def _generate_ollama(
    prompt: str,
    *,
    system: str | None,
    json_schema: dict | None,
) -> str:
    base_url = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    model = os.environ.get("OLLAMA_MODEL", "granite3.3:8b")
    num_ctx = int(os.environ.get("OLLAMA_NUM_CTX", "8192"))

    try:
        import ollama  # noqa: PLC0415
    except ImportError as exc:
        raise ModelUnreachableError("ollama Python package is not installed") from exc

    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    kwargs: dict = {
        "model": model,
        "messages": messages,
        # A fixed seed keeps repeated runs as close as the local backend allows.
        "options": {"temperature": 0, "seed": 42, "num_ctx": num_ctx},
    }
    if json_schema is not None:
        kwargs["format"] = json_schema

    try:
        client = ollama.Client(host=base_url)
        response = client.chat(**kwargs)
        return response.message.content
    except ollama.ResponseError as exc:
        # Model not found or other Ollama API error
        raise ModelUnreachableError(f"Ollama API error: {exc}") from exc
    except Exception as exc:
        msg = str(exc).lower()
        if any(kw in msg for kw in ("connection", "refused", "unreachable", "timeout", "connect")):
            raise ModelUnreachableError(f"Cannot reach Ollama at {base_url}: {exc}") from exc
        raise


# ---------------------------------------------------------------------------
# watsonx provider
# ---------------------------------------------------------------------------


def _generate_watsonx(
    prompt: str,
    *,
    system: str | None,
    json_schema: dict | None,  # noqa: ARG001 — not supported by watsonx; caller handles text
) -> str:
    api_key = os.environ.get("WATSONX_API_KEY")
    project_id = os.environ.get("WATSONX_PROJECT_ID")
    url = os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")

    if not api_key:
        raise ModelUnreachableError("WATSONX_API_KEY environment variable is not set")
    if not project_id:
        raise ModelUnreachableError("WATSONX_PROJECT_ID environment variable is not set")

    try:
        from ibm_watsonx_ai import APIClient, Credentials  # noqa: PLC0415
        from ibm_watsonx_ai.foundation_models import ModelInference  # noqa: PLC0415
        from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams  # noqa: PLC0415
    except ImportError as exc:
        raise ModelUnreachableError("ibm-watsonx-ai Python package is not installed") from exc

    full_prompt = prompt
    if system:
        full_prompt = f"{system}\n\n{prompt}"

    params = {
        GenParams.DECODING_METHOD: "greedy",
        GenParams.MAX_NEW_TOKENS: 4096,
    }

    try:
        credentials = Credentials(api_key=api_key, url=url)
        client = APIClient(credentials=credentials)
        model = ModelInference(
            model_id=_watsonx_model(),
            api_client=client,
            project_id=project_id,
            params=params,
        )
        result = model.generate_text(prompt=full_prompt)
        return result
    except Exception as exc:
        msg = str(exc).lower()
        if any(
            kw in msg
            for kw in (
                "unauthorized",
                "authentication",
                "forbidden",
                "invalid api key",
                "not found",
                "model not found",
                "connection",
                "timeout",
                "refused",
            )
        ):
            raise ModelUnreachableError(f"watsonx error: {exc}") from exc
        raise


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def generate(
    prompt: str,
    *,
    system: str | None = None,
    json_schema: dict | None = None,
) -> str:
    """Call the active LLM provider and return the text response.

    Parameters
    ----------
    prompt:
        The user message / instruction.
    system:
        Optional system message prepended to the conversation.
    json_schema:
        When provided, Ollama uses it as a structured-output schema (``format=``).
        watsonx ignores it; the caller is responsible for extracting JSON from text.

    Raises
    ------
    ModelUnreachableError
        On connection failures, authentication errors, missing credentials, or
        model-not-found conditions.
    """
    p = _provider()
    if p == "watsonx":
        return _generate_watsonx(prompt, system=system, json_schema=json_schema)
    return _generate_ollama(prompt, system=system, json_schema=json_schema)
