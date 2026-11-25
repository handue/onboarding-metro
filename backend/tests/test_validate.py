"""Tests for backend/pipeline/validate.py.

Covers:
- valid_map fixture passes with no issues
- each of these produces at least one issue naming the relevant field:
    missing required field, wrong type, bad enum value, bad topic_key,
    day out of range, duplicate station id, line not in lines,
    status "conflict" with conflict: null, more than 20 stations
- validate_doc_extraction: one valid, two invalid cases
- an issue inside stations[2] reports station_index == 2
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from pipeline.validate import (
    MapValidationError,
    assert_valid_map,
    validate_doc_extraction,
    validate_map,
)

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------

_FIXTURES = Path(__file__).parent / "fixtures"


def load_valid_map() -> dict:
    return json.loads((_FIXTURES / "valid_map.json").read_text())


def _one_ok_station(idx: int = 0) -> dict:
    """Return a minimal valid station dict. idx offsets the id/day to avoid duplicates."""
    return {
        "id": f"station_{idx}",
        "name": f"Station {idx}",
        "line": "tools",
        "lines": ["tools"],
        "day": max(1, min(14, idx + 1)),
        "topic_key": f"topic_{idx}",
        "roles": ["All"],
        "tasks": ["Do the thing"],
        "sources": [
            {"doc": "IT_Setup_Guide.pdf", "page": 1, "quote": "Some quote text.", "match": None}
        ],
        "status": "ok",
        "review_reason": None,
        "conflict": None,
    }


# ---------------------------------------------------------------------------
# Valid map
# ---------------------------------------------------------------------------


def test_valid_map_passes() -> None:
    data = load_valid_map()
    issues = validate_map(data)
    assert issues == [], f"Expected no issues but got: {issues}"


def test_valid_map_assert_does_not_raise() -> None:
    data = load_valid_map()
    assert_valid_map(data)  # must not raise


# ---------------------------------------------------------------------------
# Missing required field
# ---------------------------------------------------------------------------


def test_missing_field_title() -> None:
    data = load_valid_map()
    del data["title"]
    issues = validate_map(data)
    assert issues, "Expected at least one issue"
    # jsonschema reports missing-required at the parent; the field name is in the message
    assert any(
        "title" in i.message for i in issues
    ), f"Expected 'title' in an issue message, got {issues}"


def test_missing_field_station_name() -> None:
    data = load_valid_map()
    del data["stations"][0]["name"]
    issues = validate_map(data)
    assert issues
    assert any(
        "name" in i.message for i in issues
    ), f"Expected 'name' in an issue message, got {issues}"


# ---------------------------------------------------------------------------
# Wrong type
# ---------------------------------------------------------------------------


def test_wrong_type_day_string() -> None:
    data = load_valid_map()
    data["stations"][0]["day"] = "one"  # should be integer
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("day" in p for p in paths), f"Expected 'day' in paths, got {paths}"


def test_wrong_type_version_string() -> None:
    data = load_valid_map()
    data["version"] = "1"  # should be integer 1
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("version" in p for p in paths), f"Expected 'version' in paths, got {paths}"


# ---------------------------------------------------------------------------
# Bad enum value
# ---------------------------------------------------------------------------


def test_bad_enum_line_id() -> None:
    data = load_valid_map()
    data["stations"][0]["line"] = "marketing"
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("line" in p for p in paths), f"Expected 'line' in paths, got {paths}"


def test_bad_enum_role() -> None:
    data = load_valid_map()
    data["stations"][0]["roles"] = ["Manager"]
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("roles" in p for p in paths), f"Expected 'roles' in paths, got {paths}"


def test_bad_enum_status() -> None:
    data = load_valid_map()
    data["stations"][0]["status"] = "pending"
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("status" in p for p in paths), f"Expected 'status' in paths, got {paths}"


# ---------------------------------------------------------------------------
# Bad topic_key
# ---------------------------------------------------------------------------


def test_bad_topic_key_uppercase() -> None:
    data = load_valid_map()
    data["stations"][0]["topic_key"] = "2FA_Setup"  # uppercase not allowed
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("topic_key" in p for p in paths), f"Expected 'topic_key' in paths, got {paths}"


def test_bad_topic_key_leading_underscore() -> None:
    data = load_valid_map()
    data["stations"][0]["topic_key"] = "_setup"  # must start with [a-z0-9]
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("topic_key" in p for p in paths), f"Expected 'topic_key' in paths, got {paths}"


# ---------------------------------------------------------------------------
# Day out of range
# ---------------------------------------------------------------------------


def test_day_zero() -> None:
    data = load_valid_map()
    data["stations"][0]["day"] = 0
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("day" in p for p in paths), f"Expected 'day' in paths, got {paths}"


def test_day_fifteen() -> None:
    data = load_valid_map()
    data["stations"][0]["day"] = 15
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("day" in p for p in paths), f"Expected 'day' in paths, got {paths}"


# ---------------------------------------------------------------------------
# Duplicate station id
# ---------------------------------------------------------------------------


def test_duplicate_station_id() -> None:
    data = load_valid_map()
    # Give two stations the same id
    data["stations"][1]["id"] = data["stations"][0]["id"]
    issues = validate_map(data)
    assert issues
    # At least one issue should reference the second occurrence
    dup_issues = [i for i in issues if "id" in i.path and "Duplicate" in i.message]
    assert dup_issues, f"Expected duplicate-id issue, got {issues}"


# ---------------------------------------------------------------------------
# line not in lines (cross-field rule)
# ---------------------------------------------------------------------------


def test_primary_line_not_in_lines_array() -> None:
    data = load_valid_map()
    # Set line to "people" but keep lines as ["tools"]
    data["stations"][0]["line"] = "people"
    data["stations"][0]["lines"] = ["tools"]
    issues = validate_map(data)
    assert issues
    cross = [i for i in issues if "line" in i.path and "not present" in i.message]
    assert cross, f"Expected cross-field line issue, got {issues}"


# ---------------------------------------------------------------------------
# status "conflict" with conflict: null
# ---------------------------------------------------------------------------


def test_conflict_status_with_null_conflict() -> None:
    data = load_valid_map()
    data["stations"][0]["status"] = "conflict"
    data["stations"][0]["conflict"] = None
    issues = validate_map(data)
    assert issues
    conflict_issues = [i for i in issues if "conflict" in i.path and "null" in i.message]
    assert conflict_issues, f"Expected conflict/null mismatch issue, got {issues}"


# ---------------------------------------------------------------------------
# More than 20 stations
# ---------------------------------------------------------------------------


def test_more_than_20_stations() -> None:
    data = load_valid_map()
    # Pad to 21 stations
    while len(data["stations"]) < 21:
        idx = len(data["stations"])
        data["stations"].append(_one_ok_station(idx))
    issues = validate_map(data)
    assert issues
    paths = [i.path for i in issues]
    assert any("stations" in p for p in paths), f"Expected 'stations' in paths, got {paths}"


# ---------------------------------------------------------------------------
# assert_valid_map raises MapValidationError
# ---------------------------------------------------------------------------


def test_assert_valid_map_raises() -> None:
    data = load_valid_map()
    del data["title"]
    with pytest.raises(MapValidationError) as exc_info:
        assert_valid_map(data)
    assert "title" in str(exc_info.value)


# ---------------------------------------------------------------------------
# station_index on a failure inside stations[2]
# ---------------------------------------------------------------------------


def test_station_index_reported_correctly() -> None:
    data = load_valid_map()
    # Ensure there are at least 3 stations (fixture has 5, but be safe)
    while len(data["stations"]) < 3:
        idx = len(data["stations"])
        data["stations"].append(_one_ok_station(idx))
    # Break stations[2] with an invalid day
    data["stations"][2]["day"] = 999
    issues = validate_map(data)
    day_issues = [i for i in issues if "day" in i.path]
    assert day_issues, f"Expected a day-related issue, got {issues}"
    assert any(
        i.station_index == 2 for i in day_issues
    ), f"Expected station_index == 2 in {day_issues}"


# ---------------------------------------------------------------------------
# validate_doc_extraction
# ---------------------------------------------------------------------------


_VALID_DOC_EXTRACTION = {
    "stations": [
        {
            "name": "2FA Setup",
            "line": "tools",
            "day": 1,
            "topic_key": "2fa_setup",
            "roles": ["All"],
            "tasks": ["Download Okta Verify", "Scan the QR code"],
            "quote": "You must complete 2FA setup by the end of Day 1.",
            "page": 2,
        }
    ]
}


def test_validate_doc_extraction_valid() -> None:
    issues = validate_doc_extraction(_VALID_DOC_EXTRACTION)
    assert issues == [], f"Expected no issues but got: {issues}"


def test_validate_doc_extraction_missing_line() -> None:
    bad = copy.deepcopy(_VALID_DOC_EXTRACTION)
    del bad["stations"][0]["line"]
    issues = validate_doc_extraction(bad)
    assert issues
    # jsonschema reports missing-required at the parent; the field name is in the message
    assert any(
        "line" in i.message for i in issues
    ), f"Expected 'line' in an issue message, got {issues}"


def test_validate_doc_extraction_bad_line_enum() -> None:
    bad = copy.deepcopy(_VALID_DOC_EXTRACTION)
    bad["stations"][0]["line"] = "hr"  # not a valid LineId
    issues = validate_doc_extraction(bad)
    assert issues
    paths = [i.path for i in issues]
    assert any("line" in p for p in paths), f"Expected 'line' in paths, got {paths}"
