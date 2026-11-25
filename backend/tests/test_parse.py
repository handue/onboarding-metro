"""Tests for backend/pipeline/parse.py.

Docling is fully mocked — no model is loaded.

Covered cases:
1. Live parse succeeds → cache written, status "parsed", cached False
2. Live parse fails, cache exists → returns cached doc with status "cached", cached True
3. Live parse fails, no cache → returns status "error", cached False
4. Timeout counts as failure (falls back to cache when present)
5. SSE endpoint emits events in the right order with the right counts
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app

client = TestClient(app, raise_server_exceptions=True)

# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

_FAKE_DOC = {
    "filename": "Fake.pdf",
    "pages": 3,
    "markdown": "# Fake\n\nSome content.",
    "page_texts": [
        {"page": 1, "text": "Some content."},
        {"page": 2, "text": "More content."},
        {"page": 3, "text": "Final page."},
    ],
    "status": "parsed",
    "cached": False,
    "error": None,
}


def _make_fake_doc(**overrides) -> dict:
    return {**_FAKE_DOC, **overrides}


# ---------------------------------------------------------------------------
# Unit tests for parse_pdf
# ---------------------------------------------------------------------------


def test_live_parse_writes_cache(tmp_path: Path) -> None:
    """Successful live parse → cache file written, status 'parsed'."""
    pdf = tmp_path / "Test.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    cache_dir = tmp_path / "parsed"

    expected = _make_fake_doc(filename="Test.pdf")

    with (
        patch("pipeline.parse._live_parse", return_value=expected) as mock_live,
        patch("pipeline.parse._CACHE_DIR", cache_dir),
    ):
        from pipeline.parse import parse_pdf

        result = parse_pdf(pdf)

    mock_live.assert_called_once_with(pdf)
    assert result["status"] == "parsed"
    assert result["cached"] is False
    # Cache file must exist
    cache_file = cache_dir / "Test.json"
    assert cache_file.exists(), "Cache file was not written"
    cached_data = json.loads(cache_file.read_text())
    assert cached_data["pages"] == 3


def test_live_fail_with_cache_returns_cached(tmp_path: Path) -> None:
    """Live parse fails, cache exists → status 'cached', cached True."""
    pdf = tmp_path / "Test.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    cache_dir = tmp_path / "parsed"
    cache_dir.mkdir()

    # Pre-write a cache file
    cached_doc = _make_fake_doc(filename="Test.pdf", status="parsed", cached=False)
    (cache_dir / "Test.json").write_text(json.dumps(cached_doc))

    with (
        patch("pipeline.parse._live_parse", side_effect=RuntimeError("docling failed")),
        patch("pipeline.parse._CACHE_DIR", cache_dir),
    ):
        from pipeline.parse import parse_pdf

        result = parse_pdf(pdf)

    assert result["status"] == "cached"
    assert result["cached"] is True
    assert "docling failed" in (result["error"] or "")
    assert result["pages"] == 3


def test_live_fail_no_cache_returns_error(tmp_path: Path) -> None:
    """Live parse fails, no cache → status 'error', cached False."""
    pdf = tmp_path / "Missing.pdf"
    pdf.write_bytes(b"%PDF fake")
    cache_dir = tmp_path / "parsed"
    cache_dir.mkdir()

    with (
        patch("pipeline.parse._live_parse", side_effect=RuntimeError("parse error")),
        patch("pipeline.parse._CACHE_DIR", cache_dir),
    ):
        from pipeline.parse import parse_pdf

        result = parse_pdf(pdf)

    assert result["status"] == "error"
    assert result["cached"] is False
    assert "parse error" in (result["error"] or "")
    assert result["pages"] == 0


def test_timeout_uses_cache(tmp_path: Path) -> None:
    """Timeout during live parse → falls back to cache, status 'cached'."""
    pdf = tmp_path / "Slow.pdf"
    pdf.write_bytes(b"%PDF fake")
    cache_dir = tmp_path / "parsed"
    cache_dir.mkdir()

    cached_doc = _make_fake_doc(filename="Slow.pdf", pages=2)
    (cache_dir / "Slow.json").write_text(json.dumps(cached_doc))

    def _slow_parse(_path: Path):
        time.sleep(10)  # will be killed by timeout
        return _FAKE_DOC  # pragma: no cover

    with (
        patch("pipeline.parse._live_parse", side_effect=_slow_parse),
        patch("pipeline.parse._CACHE_DIR", cache_dir),
    ):
        from pipeline.parse import parse_pdf

        result = parse_pdf(pdf, timeout_seconds=1)

    assert result["status"] == "cached"
    assert result["cached"] is True
    assert "timeout" in (result["error"] or "")


# ---------------------------------------------------------------------------
# SSE endpoint tests (FastAPI TestClient, fully mocked parse_all)
# ---------------------------------------------------------------------------

_MOCK_EVENTS = [
    {"type": "start", "total": 2},
    {"type": "doc_started", "filename": "A.pdf", "index": 0},
    {
        "type": "doc_done",
        "filename": "A.pdf",
        "index": 0,
        "pages": 2,
        "status": "parsed",
        "cached": False,
        "seconds": 1.5,
        "error": None,
    },
    {"type": "doc_started", "filename": "B.pdf", "index": 1},
    {
        "type": "doc_done",
        "filename": "B.pdf",
        "index": 1,
        "pages": 1,
        "status": "cached",
        "cached": True,
        "seconds": 0.1,
        "error": "docling failed",
    },
    {"type": "done", "parsed": 1, "cached": 1, "errors": 0, "seconds": 1.6},
]


def _mock_parse_all(*args, **kwargs):
    yield from _MOCK_EVENTS


def test_sse_endpoint_event_order_and_counts() -> None:
    """GET /api/parse streams events in the correct order with correct counts."""
    with patch("pipeline.parse.parse_all", side_effect=_mock_parse_all):
        response = client.get("/api/parse", headers={"Accept": "text/event-stream"})

    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")

    # Parse SSE lines
    events = []
    for line in response.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[len("data:") :].strip()
            events.append(json.loads(payload))

    assert len(events) == len(_MOCK_EVENTS), f"Expected {len(_MOCK_EVENTS)} events, got {events}"

    # Check type sequence
    types = [e["type"] for e in events]
    assert types == ["start", "doc_started", "doc_done", "doc_started", "doc_done", "done"]

    # Check start total
    assert events[0]["total"] == 2

    # Check doc_done fields
    done_a = events[2]
    assert done_a["filename"] == "A.pdf"
    assert done_a["status"] == "parsed"
    assert done_a["cached"] is False

    done_b = events[4]
    assert done_b["filename"] == "B.pdf"
    assert done_b["status"] == "cached"
    assert done_b["cached"] is True

    # Check final summary
    summary = events[5]
    assert summary["parsed"] == 1
    assert summary["cached"] == 1
    assert summary["errors"] == 0


def test_sse_endpoint_error_document() -> None:
    """doc_done with status 'error' propagated correctly."""
    error_events = [
        {"type": "start", "total": 1},
        {"type": "doc_started", "filename": "Bad.pdf", "index": 0},
        {
            "type": "doc_done",
            "filename": "Bad.pdf",
            "index": 0,
            "pages": 0,
            "status": "error",
            "cached": False,
            "seconds": 0.5,
            "error": "corrupt PDF",
        },
        {"type": "done", "parsed": 0, "cached": 0, "errors": 1, "seconds": 0.5},
    ]

    def _mock_error(*args, **kwargs):
        yield from error_events

    with patch("pipeline.parse.parse_all", side_effect=_mock_error):
        response = client.get("/api/parse", headers={"Accept": "text/event-stream"})

    assert response.status_code == 200
    events = []
    for line in response.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            events.append(json.loads(line[len("data:") :].strip()))

    summary = events[-1]
    assert summary["errors"] == 1
    assert summary["parsed"] == 0
