"""Tests for backend/pipeline/extract.py.

The LLM is fully mocked — no network calls are made.

Covered cases:
1. Happy path: model returns valid JSON → stations annotated, file saved.
2. First attempt is invalid JSON → retry succeeds → result is "ok".
3. Both attempts are invalid JSON → result is "unusable".
4. First attempt fails top-level validation → retry succeeds.
5. Station with day -1 → clamped to 1, status "needs_review" with reason.
6. One bad station (invalid line enum) keeps others; bad station is kept and
   marked "needs_review" (repair gives it a fallback line value).
7. watsonx-style response: JSON embedded in prose is extracted correctly.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_PAGE_TEXTS = [
    {"page": 1, "text": "You must complete 2FA setup by the end of Day 1."},
    {"page": 2, "text": "Install Slack from slack.com/downloads."},
]

_PARSED_DOC = {
    "filename": "IT_Setup_Guide.pdf",
    "pages": 2,
    "markdown": "# IT Setup\n\nSome content.",
    "page_texts": _PAGE_TEXTS,
    "status": "parsed",
    "cached": False,
    "error": None,
}

_VALID_STATIONS_JSON = json.dumps(
    {
        "stations": [
            {
                "name": "2FA Setup",
                "line": "tools",
                "day": 1,
                "topic_key": "2fa_setup",
                "roles": ["All"],
                "tasks": ["Download Okta Verify", "Scan the QR code"],
                "quote": "You must complete 2FA setup by the end of Day 1.",
                "page": 1,
            },
            {
                "name": "Connect to Slack",
                "line": "tools",
                "day": 1,
                "topic_key": "slack_setup",
                "roles": ["All"],
                "tasks": ["Install Slack"],
                "quote": "Install Slack from slack.com/downloads.",
                "page": 2,
            },
        ]
    }
)


# ---------------------------------------------------------------------------
# Helper: mock generate once with a fixed LLM_PROVIDER
# ---------------------------------------------------------------------------


def _patch_generate(return_value: str, side_effect=None):
    """Patch pipeline.extract.generate and fix LLM_PROVIDER to ollama."""
    if side_effect is not None:
        return patch("pipeline.extract.generate", side_effect=side_effect)
    return patch("pipeline.extract.generate", return_value=return_value)


# ---------------------------------------------------------------------------
# 1. Happy path
# ---------------------------------------------------------------------------


def test_happy_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Model returns valid JSON → result status 'ok', stations annotated."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.chdir(tmp_path)

    with (
        _patch_generate(_VALID_STATIONS_JSON),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert len(result["stations"]) == 2
    assert result["stations"][0]["topic_key"] == "2fa_setup"
    assert result["stations"][0]["match"] >= 80
    assert result["filename"] == "IT_Setup_Guide.pdf"

    # Cache file written
    out_file = tmp_path / "IT_Setup_Guide.json"
    assert out_file.exists()


# ---------------------------------------------------------------------------
# 2. Retry then success
# ---------------------------------------------------------------------------


def test_retry_then_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """First attempt is invalid JSON; retry succeeds → result is 'ok'."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    call_count = {"n": 0}

    def _side_effect(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return "not json at all"
        return _VALID_STATIONS_JSON

    with (
        _patch_generate(None, side_effect=_side_effect),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert call_count["n"] == 2  # one retry happened


# ---------------------------------------------------------------------------
# 3. Retry then unusable
# ---------------------------------------------------------------------------


def test_retry_then_unusable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both attempts fail → result is 'unusable' with empty stations."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    with (
        _patch_generate("garbage not json"),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "unusable"
    assert result["stations"] == []


# ---------------------------------------------------------------------------
# 4. Top-level validation failure → retry succeeds
# ---------------------------------------------------------------------------


def test_top_level_validation_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """First attempt is JSON but missing 'stations' key; retry succeeds."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    bad_response = json.dumps({"data": []})  # missing "stations"
    call_count = {"n": 0}

    def _side_effect(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            return bad_response
        return _VALID_STATIONS_JSON

    with (
        _patch_generate(None, side_effect=_side_effect),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert call_count["n"] == 2


# ---------------------------------------------------------------------------
# 5. day -1 → clamped with reason
# ---------------------------------------------------------------------------


def test_day_negative_clamped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Station with day -1 is clamped to 1 and marked needs_review."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    bad_day_response = json.dumps(
        {
            "stations": [
                {
                    "name": "Some Task",
                    "line": "tools",
                    "day": -1,
                    "topic_key": "some_task",
                    "roles": ["All"],
                    "tasks": ["Do it"],
                    "quote": "You must complete 2FA setup by the end of Day 1.",
                    "page": 1,
                }
            ]
        }
    )

    with (
        _patch_generate(bad_day_response),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    station = result["stations"][0]
    assert station["day"] == 1
    assert station["status"] == "needs_review"
    assert "clamp" in (station["review_reason"] or "").lower()


# ---------------------------------------------------------------------------
# 6. One bad station kept as needs_review
# ---------------------------------------------------------------------------


def test_one_bad_station_needs_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Station with low-match quote is kept and marked needs_review."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    low_match_response = json.dumps(
        {
            "stations": [
                {
                    "name": "Good Task",
                    "line": "tools",
                    "day": 1,
                    "topic_key": "good_task",
                    "roles": ["All"],
                    "tasks": ["Do the good thing"],
                    "quote": "You must complete 2FA setup by the end of Day 1.",
                    "page": 1,
                },
                {
                    "name": "Bad Quote Task",
                    "line": "tools",
                    "day": 1,
                    "topic_key": "bad_quote",
                    "roles": ["All"],
                    "tasks": ["Something"],
                    # This quote does not appear in page_texts at all
                    "quote": "xyzzy this quote does not exist in any page text at all ever",
                    "page": 1,
                },
            ]
        }
    )

    with (
        _patch_generate(low_match_response),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert len(result["stations"]) == 2

    good = next(s for s in result["stations"] if s["topic_key"] == "good_task")
    assert good["status"] == "ok"

    bad = next(s for s in result["stations"] if s["topic_key"] == "bad_quote")
    assert bad["status"] == "needs_review"
    assert bad["review_reason"] is not None


# ---------------------------------------------------------------------------
# 7. watsonx-style JSON embedded in prose
# ---------------------------------------------------------------------------


def test_watsonx_json_in_prose(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """JSON embedded in watsonx prose response is extracted and parsed."""
    monkeypatch.setenv("LLM_PROVIDER", "watsonx")
    monkeypatch.setenv("WATSONX_API_KEY", "fake")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "fake")

    prose_response = (
        "Here is the extracted data:\n\n" + _VALID_STATIONS_JSON + "\n\nI hope this helps!"
    )

    with (
        _patch_generate(prose_response),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert len(result["stations"]) == 2


# ---------------------------------------------------------------------------
# 8. Extraction answer WITH label validates; station carries label field
# ---------------------------------------------------------------------------

_VALID_STATIONS_WITH_LABEL_JSON = json.dumps(
    {
        "stations": [
            {
                "name": "2FA Setup",
                "label": "2FA setup",
                "line": "tools",
                "day": 1,
                "topic_key": "2fa_setup",
                "roles": ["All"],
                "tasks": ["Download Okta Verify", "Scan the QR code"],
                "quote": "You must complete 2FA setup by the end of Day 1.",
                "page": 1,
            },
        ]
    }
)


def test_extraction_with_label_validates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Model answer that includes label is accepted; label appears on the station."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    with (
        _patch_generate(_VALID_STATIONS_WITH_LABEL_JSON),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    assert result["status"] == "ok"
    assert len(result["stations"]) == 1
    # label is passed through transparently (stored as-is on the station dict)
    assert result["stations"][0].get("label") == "2FA setup"


# ---------------------------------------------------------------------------
# 9. Extraction answer WITHOUT label is still repaired (station kept)
# ---------------------------------------------------------------------------


def test_extraction_without_label_repaired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Model answer missing 'label' is still repaired; station is kept."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    # _VALID_STATIONS_JSON has no label field
    with (
        _patch_generate(_VALID_STATIONS_JSON),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(_PARSED_DOC)

    # Stations must still be present even without label
    assert result["status"] == "ok"
    assert len(result["stations"]) == 2


# ---------------------------------------------------------------------------
# 10. Stitched quote is replaced with page's own words
# ---------------------------------------------------------------------------


def test_stitched_quote_replaced_by_source_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Station whose quote stitches two sentences of its page → result quote equals page words."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    page_text = (
        "New hires must register their laptop with IT before Day 1. "
        "Please contact the help desk for a loaner if needed. "
        "All devices must be encrypted using FileVault."
    )
    parsed_doc = {
        "filename": "device_policy.pdf",
        "pages": 1,
        "markdown": "",
        "page_texts": [{"page": 1, "text": page_text}],
        "status": "parsed",
        "cached": False,
        "error": None,
    }

    # Model stitches sentence 3 then sentence 1 — in reverse order with other text between them
    stitched_quote = (
        "All devices must be encrypted using FileVault. "
        "New hires must register their laptop with IT before Day 1."
    )
    model_response = json.dumps(
        {
            "stations": [
                {
                    "name": "Register Device",
                    "line": "tools",
                    "day": 1,
                    "topic_key": "device_registration",
                    "roles": ["All"],
                    "tasks": ["Register laptop with IT"],
                    "quote": stitched_quote,
                    "page": 1,
                }
            ]
        }
    )

    with (
        _patch_generate(model_response),
        patch("pipeline.extract._EXTRACTIONS_DIR", tmp_path),
    ):
        from pipeline.extract import extract_document

        result = extract_document(parsed_doc)

    assert result["status"] == "ok"
    station = result["stations"][0]
    # Must not be flagged for low match
    assert station["match"] >= 90, f"Expected >= 90, got {station['match']}"
    assert station["status"] == "ok", f"Expected 'ok', got {station['status']!r}"
    # quote is the page's own words, not the model's stitched version
    assert "\u2026" in station["quote"], "Expected page words joined with ' … '"
    assert station["quote"] != stitched_quote, "quote should be replaced with page source text"


# ---------------------------------------------------------------------------
# 11. Prompt quote rule forbids heading words
# ---------------------------------------------------------------------------


def test_prompt_quote_rule_forbids_heading_words() -> None:
    """_build_prompt contains 'list item', 'heading', and the badge example quote."""
    from pipeline.extract import _build_prompt

    prompt = _build_prompt("Document: x.pdf")
    assert "list item" in prompt, "prompt must mention 'list item'"
    assert "heading" in prompt, "prompt must mention 'heading'"
    assert "Order your ID badge from Facilities." in prompt, "prompt must contain the example quote"


# ---------------------------------------------------------------------------
# 12. Prompt line rule uses action, not section heading
# ---------------------------------------------------------------------------


def test_prompt_line_rule_uses_action_not_section() -> None:
    """_build_prompt contains 'not from the heading' and 'shadowing'."""
    from pipeline.extract import _build_prompt

    prompt = _build_prompt("Document: x.pdf")
    assert "not from the heading" in prompt, "prompt must mention 'not from the heading'"
    assert "shadowing" in prompt, "prompt must mention 'shadowing'"
