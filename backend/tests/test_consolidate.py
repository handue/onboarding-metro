"""Tests for backend/pipeline/consolidate.py.

All model calls are mocked — no network or Ollama calls.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from pipeline.consolidate import consolidate
from pipeline.llm import ModelUnreachableError

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_DOC_RESULTS = [
    {
        "filename": "IT_Setup_Guide.pdf",
        "status": "ok",
        "stations": [
            {
                "name": "Set up 2FA",
                "line": "tools",
                "day": 1,
                "topic_key": "2fa_setup",
                "roles": ["All"],
                "tasks": ["Download app", "Scan QR code"],
                "quote": "You must complete 2FA setup by the end of Day 1.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 95,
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
                "status": "ok",
                "review_reason": None,
                "match": 90,
            },
        ],
    },
    {
        "filename": "Security_Policy.pdf",
        "status": "ok",
        "stations": [
            {
                "name": "Complete 2FA enrollment",
                "line": "policies",
                "day": 5,
                "topic_key": "2fa_enrollment",
                "roles": ["All"],
                "tasks": ["Enroll in 2FA"],
                "quote": "New employees must complete 2FA enrollment within their first week.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 92,
            },
        ],
    },
]

# ids: d0s0 (IT_Setup 2fa_setup), d0s1 (IT_Setup slack_setup), d1s0 (Security 2fa_enrollment)


def _merge_response(merges):
    """Return a JSON string with the merge-only protocol."""
    return json.dumps({"merges": merges})


# ---------------------------------------------------------------------------
# 1. Valid merges — happy path
# ---------------------------------------------------------------------------


def test_valid_merges(monkeypatch):
    """Model returns a valid merge → consolidated group plus singletons."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    response = _merge_response(
        [
            {
                "topic_key": "2fa_setup",
                "name": "Set up Two-Factor Authentication",
                "line": "tools",
                "members": ["d0s0", "d1s0"],
            }
        ]
    )
    mock_gen = MagicMock(return_value=response)

    groups, fallback, repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is False
    assert repairs == 0
    assert mock_gen.call_count == 1
    # One merged group + one singleton (d0s1)
    assert len(groups) == 2
    all_members = [m for g in groups for m in g["members"]]
    assert set(all_members) == {"d0s0", "d0s1", "d1s0"}


# ---------------------------------------------------------------------------
# 2. Empty merges list → all singletons
# ---------------------------------------------------------------------------


def test_empty_merges_all_singletons(monkeypatch):
    """Model returns empty merges list → every id becomes its own singleton."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    mock_gen = MagicMock(return_value=_merge_response([]))

    groups, fallback, repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is False
    assert len(groups) == 3  # one per station
    all_members = [m for g in groups for m in g["members"]]
    assert set(all_members) == {"d0s0", "d0s1", "d1s0"}


# ---------------------------------------------------------------------------
# 3. Duplicate id in two merges → kept in first, repairs >= 1
# ---------------------------------------------------------------------------


def test_duplicate_id_repaired(monkeypatch):
    """An id appearing in two merges is kept only in the first; repairs >= 1."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    response = _merge_response(
        [
            {
                "topic_key": "2fa_setup",
                "name": "Set up 2FA",
                "line": "tools",
                "members": ["d0s0", "d1s0"],
            },
            {
                "topic_key": "2fa_dup",
                "name": "2FA again",
                "line": "policies",
                "members": ["d1s0", "d0s1"],  # d1s0 duplicated
            },
        ]
    )
    mock_gen = MagicMock(return_value=response)

    groups, fallback, repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is False
    assert repairs >= 1
    # d1s0 must appear exactly once across all groups
    all_members = [m for g in groups for m in g["members"]]
    assert all_members.count("d1s0") == 1


# ---------------------------------------------------------------------------
# 4. Unknown id → ignored, counted
# ---------------------------------------------------------------------------


def test_unknown_id_ignored(monkeypatch):
    """An id not in doc_results is ignored and counted as a repair."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    response = _merge_response(
        [
            {
                "topic_key": "2fa_setup",
                "name": "Set up 2FA",
                "line": "tools",
                "members": ["d0s0", "d9s9"],  # d9s9 is unknown
            }
        ]
    )
    mock_gen = MagicMock(return_value=response)

    groups, fallback, repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is False
    assert repairs >= 1
    # d9s9 must not appear in any group
    all_members = [m for g in groups for m in g["members"]]
    assert "d9s9" not in all_members


# ---------------------------------------------------------------------------
# 5. Merge dissolved to 1 member → singleton, repairs >= 1
# ---------------------------------------------------------------------------


def test_merge_dissolved_to_singleton(monkeypatch):
    """A merge left with 1 member after repair is dissolved; repairs >= 1."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    response = _merge_response(
        [
            {
                "topic_key": "2fa_setup",
                "name": "Set up 2FA",
                "line": "tools",
                "members": ["d0s0", "d9s9"],  # d9s9 unknown → group dissolves
            }
        ]
    )
    mock_gen = MagicMock(return_value=response)

    groups, fallback, repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is False
    assert repairs >= 1
    # d0s0 stays as singleton (not inside a 2-member group)
    solo = [g for g in groups if g["members"] == ["d0s0"]]
    assert len(solo) == 1


# ---------------------------------------------------------------------------
# 6. Not JSON twice → fallback is True, 2 calls
# ---------------------------------------------------------------------------


def test_bad_response_fallback(monkeypatch):
    """Model returns invalid JSON on both attempts → exact-key fallback used."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    mock_gen = MagicMock(return_value="not json at all")

    groups, fallback, _repairs = consolidate(_DOC_RESULTS, generate_fn=mock_gen)

    assert fallback is True
    assert mock_gen.call_count == 2
    keys = {g["topic_key"] for g in groups}
    assert "2fa_setup" in keys
    assert "slack_setup" in keys
    assert "2fa_enrollment" in keys


# ---------------------------------------------------------------------------
# 7. First answer not JSON, second valid → 2 calls, no fallback
# ---------------------------------------------------------------------------


def test_retry_success(monkeypatch):
    """First attempt bad JSON; retry returns valid merges → no fallback."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    good = _merge_response(
        [
            {
                "topic_key": "2fa_setup",
                "name": "Set up 2FA",
                "line": "tools",
                "members": ["d0s0", "d1s0"],
            }
        ]
    )

    call_count = {"n": 0}

    def _side_effect(*args, **kwargs):
        call_count["n"] += 1
        return "not json" if call_count["n"] == 1 else good

    groups, fallback, _repairs = consolidate(_DOC_RESULTS, generate_fn=_side_effect)

    assert fallback is False
    assert call_count["n"] == 2
    all_members = [m for g in groups for m in g["members"]]
    assert set(all_members) == {"d0s0", "d0s1", "d1s0"}


# ---------------------------------------------------------------------------
# 8. ModelUnreachableError propagates
# ---------------------------------------------------------------------------


def test_unreachable_propagates(monkeypatch):
    """ModelUnreachableError from generate_fn propagates out of consolidate."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    def _raise(*args, **kwargs):
        raise ModelUnreachableError("Cannot reach Ollama")

    with pytest.raises(ModelUnreachableError):
        consolidate(_DOC_RESULTS, generate_fn=_raise)


# ---------------------------------------------------------------------------
# 9. Member guard: unrelated member removed, 2FA member kept
# ---------------------------------------------------------------------------


def test_member_guard_removes_unrelated_station(monkeypatch):
    """Sign Employment Agreement must be removed from a 2fa_setup merge;
    Set up Two-Factor Authentication (2FA) must stay."""
    monkeypatch.setenv("LLM_PROVIDER", "ollama")

    doc_results = [
        {
            "filename": "IT_Setup_Guide.pdf",
            "status": "ok",
            "stations": [
                {
                    "name": "Set up Two-Factor Authentication (2FA)",
                    "line": "tools",
                    "day": 1,
                    "topic_key": "2fa_setup",
                    "roles": ["All"],
                    "tasks": ["Download app", "Scan QR code"],
                    "quote": "You must complete 2FA setup by the end of Day 1.",
                    "page": 1,
                    "status": "ok",
                    "review_reason": None,
                    "match": 95,
                },
                {
                    "name": "Sign Employment Agreement",
                    "line": "policies",
                    "day": 1,
                    "topic_key": "employment_agreement",
                    "roles": ["All"],
                    "tasks": ["Sign the form"],
                    "quote": "Sign your employment agreement on your first day.",
                    "page": 2,
                    "status": "ok",
                    "review_reason": None,
                    "match": 90,
                },
            ],
        },
        {
            "filename": "Security_Policy.pdf",
            "status": "ok",
            "stations": [
                {
                    "name": "Complete 2FA enrollment",
                    "line": "policies",
                    "day": 5,
                    "topic_key": "2fa_enrollment",
                    "roles": ["All"],
                    "tasks": ["Enroll in 2FA"],
                    "quote": "New employees must complete 2FA enrollment within their first week.",
                    "page": 1,
                    "status": "ok",
                    "review_reason": None,
                    "match": 92,
                },
            ],
        },
    ]
    # ids: d0s0 (2fa_setup), d0s1 (employment_agreement), d1s0 (2fa_enrollment)
    # Model incorrectly puts all three into 2fa_setup merge
    response = json.dumps(
        {
            "merges": [
                {
                    "topic_key": "2fa_setup",
                    "name": "Set up Two-Factor Authentication",
                    "line": "tools",
                    "members": ["d0s0", "d1s0", "d0s1"],
                }
            ]
        }
    )
    mock_gen = MagicMock(return_value=response)

    groups, fallback, repairs = consolidate(doc_results, generate_fn=mock_gen)

    assert fallback is False
    # The guard must have removed d0s1 (Sign Employment Agreement)
    assert repairs >= 1

    # Find the 2fa group
    twofa_groups = [g for g in groups if g["topic_key"] == "2fa_setup"]
    assert len(twofa_groups) == 1
    assert "d0s0" in twofa_groups[0]["members"]
    assert "d1s0" in twofa_groups[0]["members"]
    assert "d0s1" not in twofa_groups[0]["members"]

    # d0s1 must exist as its own singleton
    all_members = [m for g in groups for m in g["members"]]
    assert "d0s1" in all_members
    assert all_members.count("d0s1") == 1
