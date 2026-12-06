"""Tests for pipeline/insights.py and the progress/insights API endpoints."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import main
import pipeline.insights as insights

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

MAP_DATA = {
    "stations": [
        {
            "id": "s1",
            "name": "Security Training",
            "line": "policies",
            "day": 2,
            "tasks": [],
            "sources": [
                {"doc": "policy.pdf", "page": 5, "quote": "Complete by day 2.", "match": 0.9}
            ],
        },
        {
            "id": "s2",
            "name": "Laptop Setup",
            "line": "tools",
            "day": 1,
            "tasks": [],
            "sources": [
                {
                    "doc": "it-guide.pdf",
                    "page": 3,
                    "quote": "Setup your laptop first.",
                    "match": 0.8,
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
        {
            "id": "s4",
            "name": "Payroll Enrolment",
            "line": "policies",
            "day": 4,
            "tasks": [],
            "sources": [
                {
                    "doc": "hr-handbook.pdf",
                    "page": 10,
                    "quote": "Enrol by end of week 1.",
                    "match": 0.95,
                }
            ],
        },
        {
            "id": "s5",
            "name": "Badge Access",
            "line": "tools",
            "day": 5,
            "tasks": [],
            "sources": [
                {
                    "doc": "facilities.pdf",
                    "page": 2,
                    "quote": "Request badge on day 5.",
                    "match": 0.7,
                }
            ],
            "owner": "IT",
        },
        {
            "id": "s6",
            "name": "Manager 1-1",
            "line": "people",
            "day": 6,
            "tasks": [],
            "sources": [],
        },
    ]
}

HIRE_BASE = {
    "hire_id": "hire-001",
    "name": "Alice Smith",
    "role": "Engineer",
    "start_date": "2025-01-06",
    "cal_day": 5,
    "done": ["s2"],
    "late": ["s1", "s3"],
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_PUBLISHED_MAP", tmp_path / "published_map.json")
    monkeypatch.setattr(main, "_PROGRESS", tmp_path / "progress.json")
    return TestClient(main.app)


@pytest.fixture()
def client_with_map(tmp_path, monkeypatch):
    pub = tmp_path / "published_map.json"
    pub.write_text(json.dumps(MAP_DATA))
    monkeypatch.setattr(main, "_PUBLISHED_MAP", pub)
    monkeypatch.setattr(main, "_PROGRESS", tmp_path / "progress.json")
    return TestClient(main.app)


# ---------------------------------------------------------------------------
# aggregate() unit tests
# ---------------------------------------------------------------------------


def test_aggregate_counts_hires():
    records = [HIRE_BASE, {**HIRE_BASE, "hire_id": "hire-002", "late": [], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    assert agg["hires"] == 2


def test_aggregate_late_and_done_counts():
    # hire-001: s1 late, s2 done
    # hire-h2:  s1 late, s2 late
    records = [
        {**HIRE_BASE, "late": ["s1"], "done": ["s2"]},
        {**HIRE_BASE, "hire_id": "h2", "late": ["s1", "s2"], "done": []},
    ]
    agg = insights.aggregate(MAP_DATA, records)
    s1 = next(s for s in agg["stuck"] if s["id"] == "s1")
    assert s1["late"] == 2  # both hires have s1 late
    assert s1["done"] == 0  # neither hire has s1 in done
    # s2 is late only for h2
    s2 = next(s for s in agg["stuck"] if s["id"] == "s2")
    assert s2["late"] == 1
    assert s2["done"] == 1  # hire-001 has s2 in done


def test_aggregate_ordering_late_desc_then_day_asc():
    # s1 has 2 late, s2 has 1 late — s1 must come first
    records = [
        {**HIRE_BASE, "late": ["s1", "s2"], "done": []},
        {**HIRE_BASE, "hire_id": "h2", "late": ["s1"], "done": []},
    ]
    agg = insights.aggregate(MAP_DATA, records)
    assert agg["stuck"][0]["id"] == "s1"
    assert agg["stuck"][1]["id"] == "s2"


def test_aggregate_tie_breaks_by_day_asc():
    # s1 day=2, s2 day=1 — both late for 1 hire; s2 must come first (lower day)
    records = [{**HIRE_BASE, "late": ["s1", "s2"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    ids = [s["id"] for s in agg["stuck"]]
    assert ids.index("s2") < ids.index("s1")


def test_aggregate_max_5_stuck():
    # Make all 6 stations late for 1 hire
    records = [{**HIRE_BASE, "late": ["s1", "s2", "s3", "s4", "s5", "s6"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    assert len(agg["stuck"]) == 5


def test_aggregate_owner_fallback_line():
    # s1 is on line "policies" with no explicit owner -> HR
    # s2 is on line "tools" -> IT
    # s3 has explicit owner "Manager"
    records = [{**HIRE_BASE, "late": ["s1", "s2", "s3"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    owners = {s["id"]: s["owner"] for s in agg["stuck"]}
    assert owners["s1"] == "HR"
    assert owners["s2"] == "IT"
    assert owners["s3"] == "Manager"


def test_aggregate_owners_dict_excludes_zero():
    # Only s1 is late; owner=HR. owners should only contain HR.
    records = [{**HIRE_BASE, "late": ["s1"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    assert "HR" in agg["owners"]
    assert all(v > 0 for v in agg["owners"].values())
    # Manager, IT should not appear if no late stations belong to them
    assert "IT" not in agg["owners"]
    assert "Manager" not in agg["owners"]


def test_aggregate_no_records_returns_empty_stuck():
    agg = insights.aggregate(MAP_DATA, [])
    assert agg["hires"] == 0
    assert agg["stuck"] == []
    assert agg["owners"] == {}


def test_aggregate_source_fields_populated():
    records = [{**HIRE_BASE, "late": ["s1"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    s1 = agg["stuck"][0]
    assert s1["quote"] == "Complete by day 2."
    assert s1["doc"] == "policy.pdf"
    assert s1["page"] == 5


def test_aggregate_no_sources_empty_strings():
    records = [{**HIRE_BASE, "late": ["s3"], "done": []}]
    agg = insights.aggregate(MAP_DATA, records)
    s3 = agg["stuck"][0]
    assert s3["quote"] == ""
    assert s3["doc"] == ""


# ---------------------------------------------------------------------------
# summarize() unit tests
# ---------------------------------------------------------------------------


def _make_agg(late_count=2, hires=5):
    return {
        "hires": hires,
        "stuck": [
            {
                "id": "s1",
                "name": "Security Training",
                "owner": "HR",
                "day": 2,
                "late": late_count,
                "done": 3,
                "quote": "Complete by day 2.",
                "doc": "policy.pdf",
                "page": 5,
            }
        ],
        "owners": {"HR": late_count},
    }


def test_summarize_empty_stuck_no_call():
    called = []

    def fake_gen(*args, **kwargs):
        called.append(True)
        return '{"summary": "some text"}'

    agg = {"hires": 3, "stuck": [], "owners": {}}
    text, note = insights.summarize(agg, generate_fn=fake_gen)
    assert text is None
    assert note == "No new hire is behind."
    assert called == []


def test_summarize_good_json_returns_text_and_note():
    agg = _make_agg()

    def fake_gen(*args, **kwargs):
        return (
            '{"summary": "2 of 5 new hires are stuck on day 2 Security Training.'
            ' HR should follow up. Remind them to complete it by day 2."}'
        )

    text, note = insights.summarize(agg, generate_fn=fake_gen)
    assert text is not None
    assert "2" in text
    assert note == "Written by IBM Granite from the numbers above."


def test_summarize_bad_number_retries_twice_then_returns_note():
    # 999 is not in the allowed set — grounding fails both times
    call_count = []

    def fake_gen(*args, **kwargs):
        call_count.append(1)
        return '{"summary": "999 new hires are stuck."}'

    agg = _make_agg()
    text, note = insights.summarize(agg, generate_fn=fake_gen)
    assert text is None
    assert note == "The model's summary used numbers not in the data, so it was not shown."
    assert len(call_count) == 2


def test_summarize_model_unreachable():
    from pipeline.llm import ModelUnreachableError

    def fake_gen(*args, **kwargs):
        raise ModelUnreachableError("offline")

    agg = _make_agg()
    text, note = insights.summarize(agg, generate_fn=fake_gen)
    assert text is None
    assert note == "The model could not be reached."


# ---------------------------------------------------------------------------
# API endpoint tests
# ---------------------------------------------------------------------------


def test_post_valid_progress_saved(client_with_map):
    resp = client_with_map.post("/api/progress", json=HIRE_BASE)
    assert resp.status_code == 200
    assert resp.json() == {"saved": True}


def test_get_insights_reflects_posted_progress(client_with_map):
    client_with_map.post("/api/progress", json=HIRE_BASE)
    resp = client_with_map.get("/api/insights")
    assert resp.status_code == 200
    body = resp.json()
    assert body["hires"] == 1
    # s1 and s3 are late
    stuck_ids = {s["id"] for s in body["stuck"]}
    assert "s1" in stuck_ids
    assert "s3" in stuck_ids


def test_post_invalid_hire_id_returns_422(client_with_map):
    bad = {**HIRE_BASE, "hire_id": "bad id!"}
    resp = client_with_map.post("/api/progress", json=bad)
    assert resp.status_code == 422


def test_post_invalid_hire_id_too_long_returns_422(client_with_map):
    bad = {**HIRE_BASE, "hire_id": "a" * 65}
    resp = client_with_map.post("/api/progress", json=bad)
    assert resp.status_code == 422


def test_post_invalid_date_returns_422(client_with_map):
    bad = {**HIRE_BASE, "start_date": "06-01-2025"}
    resp = client_with_map.post("/api/progress", json=bad)
    assert resp.status_code == 422


def test_post_invalid_cal_day_returns_422(client_with_map):
    bad = {**HIRE_BASE, "cal_day": 0}
    resp = client_with_map.post("/api/progress", json=bad)
    assert resp.status_code == 422

    bad2 = {**HIRE_BASE, "cal_day": 61}
    resp2 = client_with_map.post("/api/progress", json=bad2)
    assert resp2.status_code == 422


def test_post_same_hire_id_replaces_record(client_with_map):
    client_with_map.post("/api/progress", json=HIRE_BASE)
    updated = {**HIRE_BASE, "cal_day": 10, "done": ["s1", "s2"], "late": []}
    client_with_map.post("/api/progress", json=updated)

    resp = client_with_map.get("/api/insights")
    assert resp.json()["hires"] == 1  # still 1, not 2
    assert resp.json()["stuck"] == []  # no late stations now


def test_get_insights_without_map_returns_404(client):
    resp = client.get("/api/insights")
    assert resp.status_code == 404
    assert "No published map yet" in resp.json()["detail"]


def test_get_insights_missing_progress_file_returns_zero_hires(client_with_map):
    # No progress posted; file doesn't exist
    resp = client_with_map.get("/api/insights")
    assert resp.status_code == 200
    assert resp.json()["hires"] == 0


def test_post_insights_summary_with_fake_generate(tmp_path, monkeypatch):
    pub = tmp_path / "published_map.json"
    pub.write_text(json.dumps(MAP_DATA))
    monkeypatch.setattr(main, "_PUBLISHED_MAP", pub)
    monkeypatch.setattr(main, "_PROGRESS", tmp_path / "progress.json")

    def fake_gen(*args, **kwargs):
        return (
            '{"summary": "2 of 5 new hires are stuck on day 2.'
            ' HR should follow up. Complete training by day 2."}'
        )

    monkeypatch.setattr(insights, "_default_generate", fake_gen)

    client = TestClient(main.app)
    # post two hires with s1 late for both
    client.post("/api/progress", json={**HIRE_BASE, "late": ["s1"], "done": []})
    client.post(
        "/api/progress",
        json={**HIRE_BASE, "hire_id": "hire-002", "late": ["s1"], "done": []},
    )

    resp = client.post("/api/insights/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["hires"] == 2
    assert body["summary"] is not None
    assert body["summary_note"] == "Written by IBM Granite from the numbers above."


def test_post_insights_summary_no_map_404(client):
    resp = client.post("/api/insights/summary")
    assert resp.status_code == 404


def test_delete_clears_progress(client_with_map):
    client_with_map.post("/api/progress", json=HIRE_BASE)
    # Confirm it's there
    assert client_with_map.get("/api/insights").json()["hires"] == 1

    resp = client_with_map.delete("/api/progress")
    assert resp.status_code == 200
    assert resp.json() == {"cleared": True}

    # Now empty
    assert client_with_map.get("/api/insights").json()["hires"] == 0
