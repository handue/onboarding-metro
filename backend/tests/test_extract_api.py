"""Tests for GET /api/extract SSE endpoint.

All model calls and file I/O for parsed docs are mocked.
No network calls are made. Uses FastAPI's synchronous TestClient.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

_PARSED_DOC_A = {
    "filename": "IT_Setup_Guide.pdf",
    "pages": 2,
    "markdown": "# IT Setup",
    "page_texts": [
        {"page": 1, "text": "You must complete 2FA setup by the end of Day 1."},
        {"page": 2, "text": "Install Slack from slack.com/downloads."},
    ],
    "status": "parsed",
    "cached": False,
    "error": None,
}

_EXTRACT_RESULT_OK = {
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
    ],
    "raw_model_text": "{}",
    "seconds": 0.1,
}

_EXTRACT_RESULT_UNUSABLE = {
    "filename": "IT_Setup_Guide.pdf",
    "status": "unusable",
    "stations": [],
    "raw_model_text": "garbage",
    "seconds": 0.1,
}

_CONSOLIDATE_GROUPS = [
    {
        "topic_key": "2fa_setup",
        "name": "Set up 2FA",
        "line": "tools",
        "members": ["d0s0"],
    }
]

_VALID_MAP = {
    "version": 1,
    "title": "Northwind Labs onboarding",
    "lines": [
        {"id": "tools", "name": "Tools", "color": "#2457D6"},
        {"id": "people", "name": "People", "color": "#C2480A"},
        {"id": "policies", "name": "Policies", "color": "#0B7D6E"},
    ],
    "stations": [
        {
            "id": "2fa_setup",
            "name": "Set up 2FA",
            "line": "tools",
            "lines": ["tools"],
            "day": 1,
            "topic_key": "2fa_setup",
            "roles": ["All"],
            "tasks": ["Download app"],
            "sources": [
                {
                    "doc": "IT_Setup_Guide.pdf",
                    "page": 1,
                    "quote": "Complete 2FA setup.",
                    "match": None,
                }
            ],
            "status": "ok",
            "review_reason": None,
            "conflict": None,
        }
    ],
    "meta": {
        "provider": "ollama",
        "model": "granite3.3:8b",
        "generated_at": "2025-11-25T00:00:00Z",
        "sample": False,
    },
}


def _collect_sse_events(response) -> list[dict]:
    """Parse SSE lines into event dicts."""
    events = []
    for line in response.text.splitlines():
        line = line.strip()
        if line.startswith("data: "):
            events.append(json.loads(line[6:]))
    return events


def _make_parsed_dir_with_one_doc(tmp_path: Path) -> Path:
    """Create a temp parsed dir with one doc json."""
    parsed_dir = tmp_path / "parsed"
    parsed_dir.mkdir()
    (parsed_dir / "IT_Setup_Guide.json").write_text(json.dumps(_PARSED_DOC_A))
    return parsed_dir


# ---------------------------------------------------------------------------
# 1. Happy path — event order
# ---------------------------------------------------------------------------


def test_happy_path_event_order(tmp_path: Path) -> None:
    """Happy path: start → doc_started → doc_done → consolidate_started →
    consolidate_done → done (sample=false). extracted_map.json is written."""
    parsed_dir = _make_parsed_dir_with_one_doc(tmp_path)
    extracted_map_path = tmp_path / "extracted_map.json"

    with (
        patch("main._PARSED_DIR", parsed_dir),
        patch("main._EXTRACTED_MAP", extracted_map_path),
        patch("main.extract_document", return_value=_EXTRACT_RESULT_OK),
        patch("main.consolidate", return_value=(_CONSOLIDATE_GROUPS, False, 0)),
        patch(
            "main.build_stations_by_id",
            return_value={"d0s0": _EXTRACT_RESULT_OK["stations"][0]},
        ),
        patch("main.build_map", return_value=(dict(_VALID_MAP), [], [])),
    ):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/extract")

    events = _collect_sse_events(response)
    types = [e["type"] for e in events]

    assert "start" in types
    assert "doc_started" in types
    assert "doc_done" in types
    assert "consolidate_started" in types
    assert "consolidate_done" in types
    assert types[-1] == "done"

    done_event = events[-1]
    assert done_event["sample"] is False
    assert "map" in done_event

    # extracted_map.json written
    assert extracted_map_path.exists()


# ---------------------------------------------------------------------------
# 2. Unreachable model → sample
# ---------------------------------------------------------------------------


def test_unreachable_returns_sample(tmp_path: Path) -> None:
    """ModelUnreachableError during extraction → done event with sample=true."""
    from pipeline.llm import ModelUnreachableError

    parsed_dir = _make_parsed_dir_with_one_doc(tmp_path)
    sample_map_path = tmp_path / "sample_map.json"
    sample_map_path.write_text(json.dumps({"version": 1, "sample": True}))

    with (
        patch("main._PARSED_DIR", parsed_dir),
        patch("main._SAMPLE_MAP", sample_map_path),
        patch("main.extract_document", side_effect=ModelUnreachableError("Cannot reach Ollama")),
    ):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/extract")

    events = _collect_sse_events(response)
    done_event = events[-1]
    assert done_event["type"] == "done"
    assert done_event["sample"] is True
    assert "reason" in done_event


# ---------------------------------------------------------------------------
# 3. All unusable → sample
# ---------------------------------------------------------------------------


def test_all_unusable_returns_sample(tmp_path: Path) -> None:
    """When all documents are unusable, done event has sample=true."""
    parsed_dir = _make_parsed_dir_with_one_doc(tmp_path)
    sample_map_path = tmp_path / "sample_map.json"
    sample_map_path.write_text(json.dumps({"version": 1, "sample": True}))

    with (
        patch("main._PARSED_DIR", parsed_dir),
        patch("main._SAMPLE_MAP", sample_map_path),
        patch("main.extract_document", return_value=_EXTRACT_RESULT_UNUSABLE),
    ):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/extract")

    events = _collect_sse_events(response)
    done_event = events[-1]
    assert done_event["type"] == "done"
    assert done_event["sample"] is True
    assert "reason" in done_event


# ---------------------------------------------------------------------------
# 4. extracted_map.json NOT written on failure
# ---------------------------------------------------------------------------


def test_extracted_map_not_written_on_failure(tmp_path: Path) -> None:
    """extracted_map.json is NOT written when model is unreachable."""
    from pipeline.llm import ModelUnreachableError

    parsed_dir = _make_parsed_dir_with_one_doc(tmp_path)
    extracted_map_path = tmp_path / "extracted_map.json"
    sample_map_path = tmp_path / "sample_map.json"
    sample_map_path.write_text(json.dumps({"version": 1, "sample": True}))

    with (
        patch("main._PARSED_DIR", parsed_dir),
        patch("main._EXTRACTED_MAP", extracted_map_path),
        patch("main._SAMPLE_MAP", sample_map_path),
        patch("main.extract_document", side_effect=ModelUnreachableError("offline")),
    ):
        client = TestClient(app, raise_server_exceptions=True)
        client.get("/api/extract")

    assert not extracted_map_path.exists()


# ---------------------------------------------------------------------------
# 5. ai_stats are stored in map_data["meta"] and written to extracted_map.json
# ---------------------------------------------------------------------------


def test_ai_stats_in_map(tmp_path: Path) -> None:
    """ai_stats are set on map_data["meta"], carried in the done event, and
    written to extracted_map.json; the resulting map validates against the schema."""
    import copy

    import jsonschema

    schema_path = Path(__file__).parent.parent / "schemas" / "map.schema.json"
    schema = json.loads(schema_path.read_text())

    parsed_dir = _make_parsed_dir_with_one_doc(tmp_path)
    extracted_map_path = tmp_path / "extracted_map.json"

    with (
        patch("main._PARSED_DIR", parsed_dir),
        patch("main._EXTRACTED_MAP", extracted_map_path),
        patch("main.extract_document", return_value=_EXTRACT_RESULT_OK),
        patch("main.consolidate", return_value=(_CONSOLIDATE_GROUPS, False, 0)),
        patch(
            "main.build_stations_by_id",
            return_value={"d0s0": _EXTRACT_RESULT_OK["stations"][0]},
        ),
        patch("main.build_map", return_value=(copy.deepcopy(_VALID_MAP), [], [])),
    ):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/extract")

    events = _collect_sse_events(response)
    done_event = next(e for e in events if e["type"] == "done")
    assert done_event["sample"] is False

    ai_stats = done_event["map"]["meta"]["ai_stats"]

    # documents == 1 (one parsed doc)
    assert ai_stats["documents"] == 1

    # tasks_extracted == stations count from _EXTRACT_RESULT_OK
    expected_tasks = len(_EXTRACT_RESULT_OK["stations"])
    assert ai_stats["tasks_extracted"] == expected_tasks

    # stations == map station count from _VALID_MAP
    expected_stations = len(_VALID_MAP["stations"])
    assert ai_stats["stations"] == expected_stations

    # extracted_map.json contains the same ai_stats
    assert extracted_map_path.exists()
    written = json.loads(extracted_map_path.read_text())
    assert written["meta"]["ai_stats"] == ai_stats

    # map still validates against the schema
    jsonschema.validate(written, schema)
