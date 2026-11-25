"""Tests for backend/eval/evaluate.py and /api/eval-summary endpoint."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from eval.evaluate import evaluate, normalise, write_outputs
from main import app

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_HERE = Path(__file__).parent


def _make_gt(*stations, conflicts=None):
    return {
        "stations": list(stations),
        "conflicts": conflicts or [],
    }


def _make_gt_station(topic_key, name, line, day, roles, sources):
    return {
        "topic_key": topic_key,
        "name": name,
        "line": line,
        "day": day,
        "roles": roles,
        "sources": sources,
    }


def _make_ai_station(name, line, day, sources, status="ok"):
    return {
        "id": name.lower().replace(" ", "_"),
        "name": name,
        "line": line,
        "lines": [line],
        "day": day,
        "roles": ["All"],
        "sources": sources,
        "status": status,
        "conflict": None,
    }


def _make_ai_map(stations, sample=False):
    return {
        "stations": stations,
        "meta": {
            "provider": "ollama",
            "model": "granite3.3:8b",
            "generated_at": "2025-01-01T00:00:00Z",
            "sample": sample,
        },
    }


# ---------------------------------------------------------------------------
# 1. normalise
# ---------------------------------------------------------------------------


def test_normalise_lowercases():
    assert normalise("Hello World") == "hello world"


def test_normalise_unifies_quotes():
    assert normalise("\u201cHello\u201d") == "'hello'"


def test_normalise_unifies_dashes():
    assert normalise("2FA\u2013setup") == "2fa-setup"


def test_normalise_collapses_whitespace():
    assert normalise("  hello   world  ") == "hello world"


# ---------------------------------------------------------------------------
# 2. Exact-quote match (same doc, same quote)
# ---------------------------------------------------------------------------


def test_exact_quote_match():
    quote = "You must complete 2FA setup by the end of Day 1."
    doc = "IT_Setup.pdf"

    gt = _make_gt(
        _make_gt_station(
            "2fa",
            "Set up 2FA",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": quote}],
        )
    )
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Set up 2FA",
                "tools",
                1,
                [{"doc": doc, "page": 1, "quote": quote, "match": 95}],
            )
        ]
    )

    result = evaluate(ai, gt)
    assert result["matched"] == 1
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0


# ---------------------------------------------------------------------------
# 3. Reworded quote (same doc) still matches via partial_ratio
# ---------------------------------------------------------------------------


def test_reworded_quote_same_doc_matches():
    doc = "IT_Setup.pdf"

    gt = _make_gt(
        _make_gt_station(
            "2fa",
            "Two-Factor Auth",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": "You must complete 2FA setup by Day 1."}],
        )
    )
    # AI has a slightly reworded but mostly-matching quote
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Two-Factor Auth",
                "tools",
                1,
                [
                    {
                        "doc": doc,
                        "page": 1,
                        "quote": "complete 2FA setup by Day 1",
                        "match": 92,
                    }
                ],
            )
        ]
    )

    result = evaluate(ai, gt)
    assert result["matched"] == 1


# ---------------------------------------------------------------------------
# 4. Same quote but different doc does NOT match via quote
# ---------------------------------------------------------------------------


def test_different_doc_no_quote_match():
    quote = "Complete 2FA setup."

    gt = _make_gt(
        _make_gt_station(
            "2fa",
            "Some Unique Station XYZ123",
            "Tools",
            1,
            ["All"],
            [{"doc": "doc_A.pdf", "page": 1, "quote": quote}],
        )
    )
    # Same quote but different doc; name is unique so name match also won't fire
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Completely Different Name",
                "tools",
                1,
                [{"doc": "doc_B.pdf", "page": 1, "quote": quote, "match": 95}],
            )
        ]
    )

    result = evaluate(ai, gt)
    assert result["matched"] == 0


# ---------------------------------------------------------------------------
# 5. One-to-one: two AI stations cannot both take one GT
# ---------------------------------------------------------------------------


def test_one_to_one_matching():
    doc = "shared.pdf"
    quote = "You must complete 2FA setup by Day 1."

    gt = _make_gt(
        _make_gt_station(
            "2fa",
            "Set up 2FA",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": quote}],
        )
    )
    # Two AI stations both matching the same GT station
    ai_st1 = _make_ai_station(
        "Set up 2FA",
        "tools",
        1,
        [{"doc": doc, "page": 1, "quote": quote, "match": 98}],
    )
    ai_st2 = _make_ai_station(
        "2FA Configuration",
        "tools",
        1,
        [{"doc": doc, "page": 1, "quote": quote, "match": 92}],
    )
    ai = _make_ai_map([ai_st1, ai_st2])

    result = evaluate(ai, gt)
    # Only one match allowed
    assert result["matched"] == 1
    assert result["precision"] == pytest.approx(0.5)
    assert result["recall"] == 1.0


# ---------------------------------------------------------------------------
# 6. Conflict caught vs missed
# ---------------------------------------------------------------------------


def test_conflict_caught():
    doc = "policy.pdf"
    quote = "Policy states remote work is allowed."

    gt = _make_gt(
        _make_gt_station(
            "remote_work",
            "Remote Work Policy",
            "Policies",
            3,
            ["All"],
            [{"doc": doc, "page": 2, "quote": quote}],
        ),
        _make_gt_station(
            "other_topic_a",
            "Zeta Gamma Alpha Onboarding",
            "Tools",
            5,
            ["All"],
            [{"doc": "other.pdf", "page": 1, "quote": "Some irrelevant text here."}],
        ),
        _make_gt_station(
            "other_topic_b",
            "Delta Epsilon Benefits Tour",
            "People",
            7,
            ["All"],
            [{"doc": "other2.pdf", "page": 1, "quote": "Another unrelated passage."}],
        ),
        conflicts=[
            {
                "topic_key": "remote_work",
                "summary": "Conflicting info",
                "a": {"doc": doc, "page": 2},
                "b": {"doc": "policy2.pdf", "page": 1},
            },
            {
                "topic_key": "other_topic_a",
                "summary": "Conflict A",
                "a": {"doc": "other.pdf", "page": 1},
                "b": {"doc": "other3.pdf", "page": 2},
            },
            {
                "topic_key": "other_topic_b",
                "summary": "Conflict B",
                "a": {"doc": "other2.pdf", "page": 1},
                "b": {"doc": "other4.pdf", "page": 3},
            },
        ],
    )
    ai_st = _make_ai_station(
        "Remote Work Policy",
        "policies",
        3,
        [{"doc": doc, "page": 2, "quote": quote, "match": 95}],
        status="conflict",
    )
    ai = _make_ai_map([ai_st])

    result = evaluate(ai, gt)
    assert result["conflict_recall"] == pytest.approx(1 / 3, abs=0.001)
    assert result["conflicts_flagged"] == 1
    assert result["conflicts_correct"] == 1


def test_conflict_missed():
    doc = "policy.pdf"
    quote = "Policy states remote work is allowed."

    gt = _make_gt(
        _make_gt_station(
            "remote_work",
            "Remote Work Policy",
            "Policies",
            3,
            ["All"],
            [{"doc": doc, "page": 2, "quote": quote}],
        ),
        _make_gt_station(
            "other_topic_a",
            "Zeta Gamma Alpha Onboarding",
            "Tools",
            5,
            ["All"],
            [{"doc": "other.pdf", "page": 1, "quote": "Some irrelevant text here."}],
        ),
        _make_gt_station(
            "other_topic_b",
            "Delta Epsilon Benefits Tour",
            "People",
            7,
            ["All"],
            [{"doc": "other2.pdf", "page": 1, "quote": "Another unrelated passage."}],
        ),
        conflicts=[
            {
                "topic_key": "remote_work",
                "summary": "Conflicting info",
                "a": {"doc": doc, "page": 2},
                "b": {"doc": "policy2.pdf", "page": 1},
            },
            {
                "topic_key": "other_topic_a",
                "summary": "Conflict A",
                "a": {"doc": "other.pdf", "page": 1},
                "b": {"doc": "other3.pdf", "page": 2},
            },
            {
                "topic_key": "other_topic_b",
                "summary": "Conflict B",
                "a": {"doc": "other2.pdf", "page": 1},
                "b": {"doc": "other4.pdf", "page": 3},
            },
        ],
    )
    # AI station matched but NOT flagged as conflict
    ai_st = _make_ai_station(
        "Remote Work Policy",
        "policies",
        3,
        [{"doc": doc, "page": 2, "quote": quote, "match": 95}],
        status="ok",
    )
    ai = _make_ai_map([ai_st])

    result = evaluate(ai, gt)
    assert result["conflict_recall"] == 0.0


# ---------------------------------------------------------------------------
# 7. Precision / recall arithmetic
# ---------------------------------------------------------------------------


def test_precision_recall_arithmetic():
    doc = "guide.pdf"

    gt_stations = [
        _make_gt_station(
            f"topic_{i}",
            f"Station {i}",
            "Tools",
            i,
            ["All"],
            [{"doc": doc, "page": i, "quote": f"Quote for station {i}."}],
        )
        for i in range(4)
    ]
    gt = _make_gt(*gt_stations)

    # 2 of 4 GT stations matched; 1 extra AI station
    ai_stations = [
        _make_ai_station(
            "Station 0",
            "tools",
            0,
            [{"doc": doc, "page": 0, "quote": "Quote for station 0.", "match": 97}],
        ),
        _make_ai_station(
            "Station 1",
            "tools",
            1,
            [{"doc": doc, "page": 1, "quote": "Quote for station 1.", "match": 97}],
        ),
        _make_ai_station(
            "Zeta Gamma Delta",
            "people",
            5,
            [{"doc": "other.pdf", "page": 1, "quote": "Something irrelevant.", "match": 97}],
        ),
    ]
    ai = _make_ai_map(ai_stations)

    result = evaluate(ai, gt)
    assert result["matched"] == 2
    assert result["precision"] == pytest.approx(2 / 3, abs=0.001)
    assert result["recall"] == pytest.approx(2 / 4, abs=0.001)


# ---------------------------------------------------------------------------
# 8. Sample map refused by evaluate (via CLI)
# ---------------------------------------------------------------------------


def test_sample_map_refused_by_cli(tmp_path):
    sample_map = {
        "stations": [],
        "meta": {
            "provider": "ollama",
            "model": "test",
            "generated_at": "2025-01-01T00:00:00Z",
            "sample": True,
        },
    }
    map_file = tmp_path / "extracted_map.json"
    map_file.write_text(json.dumps(sample_map))

    # Run the CLI as a subprocess to test sys.exit behaviour
    result = subprocess.run(
        [
            sys.executable,
            "eval/evaluate.py",
            "--map",
            str(map_file),
            "--out-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent.parent),
    )
    assert result.returncode == 1
    assert "sample" in result.stderr.lower()


# ---------------------------------------------------------------------------
# 9. Missing map file exits with code 1
# ---------------------------------------------------------------------------


def test_missing_map_exits(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "eval/evaluate.py",
            "--map",
            str(tmp_path / "nonexistent.json"),
            "--out-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        cwd=str(Path(__file__).parent.parent),
    )
    assert result.returncode == 1
    assert "not found" in result.stderr.lower()


# ---------------------------------------------------------------------------
# 10. /api/eval-summary 404 when no summary yet, 200 after writing
# ---------------------------------------------------------------------------


def test_eval_summary_404_when_missing(tmp_path):
    missing = tmp_path / "summary.json"
    with patch("main._EVAL_SUMMARY", missing):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/eval-summary")
    assert response.status_code == 404
    assert response.json()["detail"] == "No evaluation yet"


def test_eval_summary_200_after_writing(tmp_path):
    summary_data = {"matched": 5, "precision": 0.833}
    summary_file = tmp_path / "summary.json"
    summary_file.write_text(json.dumps(summary_data))

    with patch("main._EVAL_SUMMARY", summary_file):
        client = TestClient(app, raise_server_exceptions=True)
        response = client.get("/api/eval-summary")
    assert response.status_code == 200
    assert response.json()["matched"] == 5


# ---------------------------------------------------------------------------
# 11. write_outputs produces summary.json and REPORT.md
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 12. Guard: running write_outputs must not touch real backend/eval/ files
# ---------------------------------------------------------------------------


def test_write_outputs_does_not_touch_real_eval_dir(tmp_path):
    """write_outputs must only write to the directory it is given, never to
    the real backend/eval/ folder."""
    real_summary = Path(__file__).parent.parent / "eval" / "summary.json"
    if not real_summary.exists():
        pytest.skip("real summary.json does not exist; nothing to guard")

    mtime_before = real_summary.stat().st_mtime

    doc = "guide.pdf"
    gt = _make_gt(
        _make_gt_station(
            "s1",
            "Guard Station",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": "Guard quote."}],
        )
    )
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Guard Station",
                "tools",
                1,
                [{"doc": doc, "page": 1, "quote": "Guard quote.", "match": 95}],
            )
        ]
    )
    result = evaluate(ai, gt)
    write_outputs(result, tmp_path)  # output goes to tmp_path, not real eval/

    mtime_after = real_summary.stat().st_mtime
    assert mtime_before == mtime_after, "write_outputs modified real backend/eval/summary.json"


def test_write_outputs(tmp_path):
    doc = "guide.pdf"
    gt = _make_gt(
        _make_gt_station(
            "s1",
            "Station One",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": "Some quote here."}],
        )
    )
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Station One",
                "tools",
                1,
                [{"doc": doc, "page": 1, "quote": "Some quote here.", "match": 95}],
            )
        ]
    )
    result = evaluate(ai, gt)
    write_outputs(result, tmp_path)

    assert (tmp_path / "summary.json").exists()
    assert (tmp_path / "REPORT.md").exists()

    summary = json.loads((tmp_path / "summary.json").read_text())
    assert "matched_pairs" not in summary
    assert "missed" not in summary
    assert "extra" not in summary
    assert summary["matched"] == 1

    report = (tmp_path / "REPORT.md").read_text()
    assert "# Evaluation Report" in report
    assert "Matched" in report
    assert "Missed" in report
    assert "Extra" in report


# ---------------------------------------------------------------------------
# 13. Coverage: GT task absorbed into another AI station (second source)
# ---------------------------------------------------------------------------


def test_coverage_second_source_covers_gt():
    """A GT station whose quote appears only as the second source of an AI station
    is covered but not station-matched (the AI station is matched to a different GT)."""
    doc = "guide.pdf"

    gt_a = _make_gt_station(
        "task_a",
        "Task A",
        "Tools",
        1,
        ["All"],
        [{"doc": doc, "page": 1, "quote": "Complete the security training module."}],
    )
    # Task B is absorbed: its quote lives as the second source of the AI station for Task A
    gt_b = _make_gt_station(
        "task_b",
        "Task B",
        "Tools",
        2,
        ["All"],
        [{"doc": doc, "page": 2, "quote": "Register your badge at reception."}],
    )
    gt = _make_gt(gt_a, gt_b)

    # AI has only one station, matched to Task A. Its second source contains Task B's quote.
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Task A",
                "tools",
                1,
                [
                    {
                        "doc": doc,
                        "page": 1,
                        "quote": "Complete the security training module.",
                        "match": 97,
                    },
                    {
                        "doc": doc,
                        "page": 2,
                        "quote": "Register your badge at reception.",
                        "match": 96,
                    },
                ],
            )
        ]
    )

    result = evaluate(ai, gt)
    # Only 1 AI station: matches Task A one-to-one; Task B is missed in station match
    assert result["matched"] == 1
    assert result["matched"] < result["gt_stations"]  # Task B not station-matched
    # But Task B IS covered via the second source
    assert result["covered"] == 2
    assert result["coverage"] == 1.0
    assert "Task B" not in result["uncovered"]


def test_coverage_different_doc_does_not_cover():
    """A quote from a different doc must not count as coverage."""
    gt = _make_gt(
        _make_gt_station(
            "task_x",
            "Task X",
            "Tools",
            1,
            ["All"],
            [{"doc": "real_doc.pdf", "page": 1, "quote": "Complete the security training module."}],
        )
    )
    # AI source has the same quote but a different doc
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Some Other Station",
                "tools",
                1,
                [
                    {
                        "doc": "wrong_doc.pdf",
                        "page": 1,
                        "quote": "Complete the security training module.",
                        "match": 97,
                    }
                ],
            )
        ]
    )

    result = evaluate(ai, gt)
    assert result["covered"] == 0
    assert result["coverage"] == 0.0
    assert "Task X" in result["uncovered"]


def test_coverage_arithmetic():
    """2 of 3 GT stations covered -> coverage == 0.667."""
    doc = "doc.pdf"
    gt = _make_gt(
        _make_gt_station(
            "t1",
            "GT One",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": "First important step here."}],
        ),
        _make_gt_station(
            "t2",
            "GT Two",
            "Tools",
            2,
            ["All"],
            [{"doc": doc, "page": 2, "quote": "Second important step here."}],
        ),
        _make_gt_station(
            "t3",
            "GT Three",
            "Tools",
            3,
            ["All"],
            [{"doc": doc, "page": 3, "quote": "Third step totally different."}],
        ),
    )
    # AI covers GT One and GT Two but not GT Three
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Combined Station",
                "tools",
                1,
                [
                    {"doc": doc, "page": 1, "quote": "First important step here.", "match": 97},
                    {"doc": doc, "page": 2, "quote": "Second important step here.", "match": 97},
                ],
            )
        ]
    )

    result = evaluate(ai, gt)
    assert result["covered"] == 2
    assert result["coverage"] == pytest.approx(2 / 3, abs=0.001)
    assert "GT Three" in result["uncovered"]


def test_summary_json_contains_covered_and_coverage(tmp_path):
    """write_outputs must include covered and coverage in summary.json."""
    doc = "doc.pdf"
    gt = _make_gt(
        _make_gt_station(
            "t1",
            "Station One",
            "Tools",
            1,
            ["All"],
            [{"doc": doc, "page": 1, "quote": "Some important quote."}],
        ),
    )
    ai = _make_ai_map(
        [
            _make_ai_station(
                "Station One",
                "tools",
                1,
                [{"doc": doc, "page": 1, "quote": "Some important quote.", "match": 97}],
            )
        ]
    )

    result = evaluate(ai, gt)
    write_outputs(result, tmp_path)

    summary = json.loads((tmp_path / "summary.json").read_text())
    assert "covered" in summary
    assert "coverage" in summary
    assert summary["covered"] == 1
    assert summary["coverage"] == 1.0
    # Detail lists must remain absent
    assert "uncovered" not in summary
    assert "matched_pairs" not in summary


def test_folded_source_does_not_count_as_own_station():
    """A station that only carries a folded-in source of another task must not claim it."""
    laptop_quote = "Collect your laptop from the IT desk on Day 1 and log in."
    figma_quote = "Designers request a Figma seat from the design lead."
    ai = [
        {
            "name": "Request Figma Seat (Designers)",
            "sources": [
                {"doc": "IT_Setup_Guide.pdf", "page": 1, "quote": figma_quote},
                {"doc": "IT_Setup_Guide.pdf", "page": 1, "quote": laptop_quote},
            ],
        },
        {
            "name": "Collect Laptop and Verify Username",
            "sources": [{"doc": "IT_Setup_Guide.pdf", "page": 1, "quote": laptop_quote}],
        },
    ]
    gt = [
        {
            "name": "Collect and Set Up Laptop",
            "sources": [{"doc": "IT_Setup_Guide.pdf", "page": 1, "quote": laptop_quote}],
        }
    ]
    from eval.evaluate import _match_stations

    pairs, _, _ = _match_stations(ai, gt)
    assert [p["ai"] for p in pairs] == ["Collect Laptop and Verify Username"]
