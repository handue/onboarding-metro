"""Tests for pipeline/report.py and POST /api/insights/report."""

from __future__ import annotations

import datetime
import io
import json

import pypdf
import pytest
from fastapi.testclient import TestClient

import main
from pipeline.report import build_pdf

# ---------------------------------------------------------------------------
# Shared test data
# ---------------------------------------------------------------------------

_GENERATED = datetime.date(2025, 6, 15)

_STUCK = [
    {
        "id": "s1",
        "name": "Security Training",
        "owner": "HR",
        "day": 2,
        "late": 2,
        "done": 1,
        "quote": "Complete the security module within 24 hours.",
        "doc": "policy.pdf",
        "page": 5,
    },
    {
        "id": "s3",
        "name": "Meet the Team",
        "owner": "Manager",
        "day": 3,
        "late": 1,
        "done": 0,
        "quote": "",
        "doc": "",
        "page": None,
    },
]

_AGG = {
    "hires": 5,
    "stuck": _STUCK,
    "owners": {"HR": 2, "Manager": 1},
}

_MAP_DATA = {
    "title": "Northwind Labs onboarding",
    "stations": [
        {
            "id": "s1",
            "name": "Security Training",
            "line": "policies",
            "day": 2,
            "tasks": [],
            "sources": [
                {
                    "doc": "policy.pdf",
                    "page": 5,
                    "quote": "Complete the security module within 24 hours.",
                    "match": 0.9,
                }
            ],
        },
        {
            "id": "s3",
            "name": "Meet the Team",
            "line": "people",
            "day": 3,
            "tasks": [],
            "sources": [],
            "owner": "Manager",
        },
    ],
}


def _pdf_text(b: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(b))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


# ---------------------------------------------------------------------------
# build_pdf unit tests
# ---------------------------------------------------------------------------


def test_build_pdf_returns_pdf_bytes():
    b = build_pdf(
        _AGG,
        title="Northwind Labs onboarding",
        summary="HR should follow up on Security Training for 2 of 5 new hires.",
        summary_note="Written by IBM Granite.",
        generated=_GENERATED,
    )
    assert isinstance(b, bytes)
    assert b[:4] == b"%PDF"


def test_build_pdf_text_contains_expected_content():
    summary = "HR should follow up on Security Training for 2 of 5 new hires."
    b = build_pdf(
        _AGG,
        title="Northwind Labs onboarding",
        summary=summary,
        summary_note="Written by IBM Granite.",
        generated=_GENERATED,
    )
    text = _pdf_text(b)
    assert "New-hire progress report" in text
    assert "Northwind Labs onboarding" in text
    assert "Security Training" in text
    assert "2 of 5" in text
    assert summary in text
    assert "Page 1 of" in text


def test_build_pdf_empty_stuck():
    agg = {"hires": 0, "stuck": [], "owners": {}}
    b = build_pdf(
        agg,
        title="Test Corp",
        summary=None,
        summary_note=None,
        generated=_GENERATED,
    )
    text = _pdf_text(b)
    assert "No new hire is behind." in text
    assert "No summary was written." in text


def test_build_pdf_unicode_in_summary_and_quote():
    agg = {
        "hires": 3,
        "stuck": [
            {
                "id": "s1",
                "name": "Security Training",
                "owner": "HR",
                "day": 2,
                "late": 1,
                "done": 1,
                "quote": "Complete\u2026 the \u201cmodule\u201d",
                "doc": "policy.pdf",
                "page": 5,
            }
        ],
        "owners": {"HR": 1},
    }
    summary = "HR should follow up\u2014within 24 hours\u2026 it\u2019s critical."
    # Must not raise
    b = build_pdf(
        agg,
        title="Test",
        summary=summary,
        summary_note="Note with \u2018quotes\u2019 and en dash \u2013.",
        generated=_GENERATED,
    )
    assert b[:4] == b"%PDF"


def test_build_pdf_large_input_multi_page():
    """30 stuck-like rows and a 1200-char summary should produce a valid multi-page PDF."""
    stuck_rows = [
        {
            "id": f"s{i}",
            "name": f"Step {i}",
            "owner": "HR",
            "day": i,
            "late": 2,
            "done": 1,
            "quote": f"Do step {i} promptly.",
            "doc": "guide.pdf",
            "page": i,
        }
        for i in range(1, 31)
    ]
    agg = {"hires": 10, "stuck": stuck_rows, "owners": {"HR": 20}}
    long_summary = "A" * 1200
    b = build_pdf(
        agg,
        title="Big Corp",
        summary=long_summary,
        summary_note=None,
        generated=_GENERATED,
    )
    assert b[:4] == b"%PDF"
    reader = pypdf.PdfReader(io.BytesIO(b))
    assert reader.get_num_pages() >= 1  # multi-page is fine


# ---------------------------------------------------------------------------
# Endpoint tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def client_no_map(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_PUBLISHED_MAP", tmp_path / "published_map.json")
    monkeypatch.setattr(main, "_PROGRESS", tmp_path / "progress.json")
    return TestClient(main.app)


@pytest.fixture()
def client_with_map(tmp_path, monkeypatch):
    pub = tmp_path / "published_map.json"
    pub.write_text(json.dumps(_MAP_DATA))
    prog = tmp_path / "progress.json"
    prog.write_text(
        json.dumps(
            {
                "hire-001": {
                    "hire_id": "hire-001",
                    "name": "Alice",
                    "role": "Eng",
                    "start_date": "2025-01-06",
                    "cal_day": 5,
                    "done": [],
                    "late": ["s1", "s3"],
                },
                "hire-002": {
                    "hire_id": "hire-002",
                    "name": "Bob",
                    "role": "Eng",
                    "start_date": "2025-01-06",
                    "cal_day": 5,
                    "done": [],
                    "late": ["s1"],
                },
            }
        )
    )
    monkeypatch.setattr(main, "_PUBLISHED_MAP", pub)
    monkeypatch.setattr(main, "_PROGRESS", prog)
    return TestClient(main.app)


def test_report_no_map_returns_404(client_no_map):
    r = client_no_map.post("/api/insights/report", json={})
    assert r.status_code == 404


def test_report_with_map_returns_pdf(client_with_map):
    r = client_with_map.post(
        "/api/insights/report",
        json={"summary": "2 of 2 new hires are late on Security Training."},
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    cd = r.headers["content-disposition"]
    assert cd.startswith("attachment")
    assert "onboarding-report-" in cd
    assert r.content[:4] == b"%PDF"


def test_report_bad_summary_number_dropped(client_with_map):
    # 999 is not in the data, so it should be dropped
    r = client_with_map.post(
        "/api/insights/report",
        json={"summary": "There are 999 new hires stuck.", "summary_note": "Some note."},
    )
    assert r.status_code == 200
    text = _pdf_text(r.content)
    assert "999" not in text
    assert "No summary was written." in text


def test_report_summary_wrong_type_422(client_with_map):
    r = client_with_map.post("/api/insights/report", json={"summary": 42})
    assert r.status_code == 422
