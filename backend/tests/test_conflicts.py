"""Tests for pipeline/conflicts.py — model is always mocked."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

from pipeline.conflicts import (
    detect_conflicts,
    extract_constraints,
    find_candidates,
    link_conflicting_groups,
    merge_near_duplicates,
)
from pipeline.llm import ModelUnreachableError

# ---------------------------------------------------------------------------
# extract_constraints
# ---------------------------------------------------------------------------


def test_extract_notify_manager_3_days():
    result = extract_constraints("notify your manager at least 3 days in advance")
    assert (3.0, "day") in result


def test_extract_5_business_days():
    result = extract_constraints("5 business days notice is required")
    assert (5.0, "business_day") in result


def test_extract_within_24_hours():
    result = extract_constraints("within 24 hours of your last day")
    assert (24.0, "hour") in result


def test_extract_48_hour_return_window():
    result = extract_constraints("a 48-hour return window")
    assert (48.0, "hour") in result


def test_extract_end_of_day_1():
    result = extract_constraints("by the end of Day 1")
    assert (1.0, "day") in result


def test_extract_within_first_week():
    result = extract_constraints("within their first week")
    assert (1.0, "week") in result


def test_extract_no_time_constraint():
    result = extract_constraints("Please complete the form and submit it.")
    assert result == []


# ---------------------------------------------------------------------------
# find_candidates
# ---------------------------------------------------------------------------


def _make_station(sources: list[dict]) -> dict:
    return {
        "id": "s1",
        "name": "Test Station",
        "status": "ok",
        "review_reason": None,
        "conflict": None,
        "sources": sources,
    }


def test_same_document_pair_not_candidate():
    station = _make_station(
        [
            {
                "doc": "docA",
                "page": 1,
                "quote": "notify your manager at least 3 days in advance",
                "match": 0.9,
            },
            {"doc": "docA", "page": 2, "quote": "5 business days notice is required", "match": 0.8},
        ]
    )
    assert find_candidates(station) == []


def test_equal_constraints_not_candidate():
    station = _make_station(
        [
            {"doc": "docA", "page": 1, "quote": "within 3 days of your start", "match": 0.9},
            {"doc": "docB", "page": 1, "quote": "within 3 days of joining", "match": 0.8},
        ]
    )
    assert find_candidates(station) == []


def test_differing_constraints_different_docs_is_candidate():
    station = _make_station(
        [
            {
                "doc": "docA",
                "page": 1,
                "quote": "notify your manager at least 3 days in advance",
                "match": 0.9,
            },
            {"doc": "docB", "page": 2, "quote": "5 business days notice is required", "match": 0.8},
        ]
    )
    pairs = find_candidates(station)
    assert len(pairs) == 1


# ---------------------------------------------------------------------------
# detect_conflicts — helpers
# ---------------------------------------------------------------------------


def _make_map(sources_per_station: list[list[dict]]) -> dict:
    stations = []
    for i, sources in enumerate(sources_per_station):
        stations.append(
            {
                "id": f"s{i}",
                "name": f"Station {i}",
                "status": "ok",
                "review_reason": None,
                "conflict": None,
                "sources": sources,
            }
        )
    return {"stations": stations}


def _two_source_map(quote_a: str, quote_b: str, doc_a: str = "docA", doc_b: str = "docB") -> dict:
    return _make_map(
        [
            [
                {"doc": doc_a, "page": 1, "quote": quote_a, "match": 0.9},
                {"doc": doc_b, "page": 1, "quote": quote_b, "match": 0.8},
            ]
        ]
    )


# ---------------------------------------------------------------------------
# detect_conflicts — contradiction true
# ---------------------------------------------------------------------------


def test_contradiction_true_sets_conflict():
    map_data = _two_source_map(
        "notify your manager at least 3 days in advance",
        "5 business days notice is required",
    )
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "contradiction": True,
                "summary": "One policy says 3 days, another says 5 business days.",
            }
        )
    )
    updated, stats = detect_conflicts(map_data, generate_fn=mock_gen)
    station = updated["stations"][0]
    assert station["status"] == "conflict"
    assert station["conflict"] is not None
    assert station["conflict"]["resolution"] is None
    assert "summary" in station["conflict"]
    assert station["conflict"]["a"]["doc"] == "docA"
    assert station["conflict"]["b"]["doc"] == "docB"
    assert stats["confirmed"] == 1
    assert stats["candidates"] == 1


# ---------------------------------------------------------------------------
# detect_conflicts — contradiction false
# ---------------------------------------------------------------------------


def test_contradiction_false_leaves_unchanged():
    map_data = _two_source_map(
        "notify your manager at least 3 days in advance",
        "5 business days notice is required",
    )
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "contradiction": False,
                "summary": "Both passages describe the same policy.",
            }
        )
    )
    updated, stats = detect_conflicts(map_data, generate_fn=mock_gen)
    station = updated["stations"][0]
    assert station["status"] == "ok"
    assert station["conflict"] is None
    assert stats["confirmed"] == 0


# ---------------------------------------------------------------------------
# detect_conflicts — garbage response twice -> unconfirmed conflict
# ---------------------------------------------------------------------------


def test_garbage_response_twice_unconfirmed():
    map_data = _two_source_map(
        "within 24 hours of your last day",
        "a 48-hour return window",
    )
    mock_gen = MagicMock(return_value="not json at all !!!!")
    updated, stats = detect_conflicts(map_data, generate_fn=mock_gen)
    station = updated["stations"][0]
    assert station["status"] == "conflict"
    assert "not confirmed by the model" in station["conflict"]["summary"]
    assert stats["unconfirmed"] == 1
    assert stats["confirmed"] == 0
    # Two attempts made
    assert mock_gen.call_count == 2


# ---------------------------------------------------------------------------
# detect_conflicts — ModelUnreachableError -> all unconfirmed, one call
# ---------------------------------------------------------------------------


def test_unreachable_all_candidates_unconfirmed_one_call():
    # Two stations each with a candidate pair
    map_data = _make_map(
        [
            [
                {
                    "doc": "docA",
                    "page": 1,
                    "quote": "notify your manager at least 3 days in advance",
                    "match": 0.9,
                },
                {
                    "doc": "docB",
                    "page": 1,
                    "quote": "5 business days notice is required",
                    "match": 0.8,
                },
            ],
            [
                {
                    "doc": "docA",
                    "page": 2,
                    "quote": "within 24 hours of your last day",
                    "match": 0.9,
                },
                {"doc": "docB", "page": 2, "quote": "a 48-hour return window", "match": 0.8},
            ],
        ]
    )
    mock_gen = MagicMock(side_effect=ModelUnreachableError("offline"))
    updated, stats = detect_conflicts(map_data, generate_fn=mock_gen)

    # Only ONE call was made (the first candidate triggered unreachable flag)
    assert mock_gen.call_count == 1
    assert stats["candidates"] == 2
    assert stats["unconfirmed"] == 2
    assert stats["confirmed"] == 0

    for station in updated["stations"]:
        assert station["status"] == "conflict"
        assert "not confirmed by the model" in station["conflict"]["summary"]


# ---------------------------------------------------------------------------
# detect_conflicts — input map not mutated
# ---------------------------------------------------------------------------


def test_input_map_not_mutated():
    map_data = _two_source_map(
        "notify your manager at least 3 days in advance",
        "5 business days notice is required",
    )
    import copy

    original = copy.deepcopy(map_data)

    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "contradiction": True,
                "summary": "Conflict detected.",
            }
        )
    )
    detect_conflicts(map_data, generate_fn=mock_gen)

    assert map_data == original


# ---------------------------------------------------------------------------
# link_conflicting_groups
# ---------------------------------------------------------------------------


def _make_group(gid: str, name: str, topic_key: str, member_ids: list[str]) -> dict:
    return {"id": gid, "topic_key": topic_key, "name": name, "line": 1, "members": member_ids}


def _make_sbi(stations: list[dict]) -> dict:
    """Build stations_by_id from a flat list."""
    return {s["id"]: s for s in stations}


def _station(sid: str, name: str, topic_key: str, quote: str, doc: str) -> dict:
    return {"id": sid, "name": name, "topic_key": topic_key, "quote": quote, "_doc": doc}


# --- equipment-return style pair: two docs, different constraints, similar names ---


def test_link_equipment_return_candidate_found():
    """Different docs, similar names, differing time constraints -> one candidate."""
    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours of your last day.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])

    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "equipment return",
                "task_b": "equipment return",
                "same_task": True,
                "contradiction": True,
                "summary": "24h vs 48h",
            }
        )
    )
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["candidates"] == 1
    assert stats["linked"] == 1
    assert len(new_groups) == 1
    assert "s1" in new_groups[0]["members"]
    assert "s2" in new_groups[0]["members"]


# --- same-document pair -> no candidates ---


def test_link_same_document_no_candidate():
    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours of your last day.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "Employee_Handbook",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock()
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["candidates"] == 0
    mock_gen.assert_not_called()
    assert len(new_groups) == 2


# --- pair without constraints -> no candidates ---


def test_link_no_constraints_no_candidate():
    sta = _station(
        "s1",
        "Submit Paperwork",
        "paperwork",
        "Please complete all onboarding forms.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Paperwork Submission",
        "paperwork",
        "Submit your onboarding documents to HR.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Submit Paperwork", "paperwork", ["s1"]),
        _make_group("g2", "Paperwork Submission", "paperwork", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock()
    _, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["candidates"] == 0
    mock_gen.assert_not_called()


# --- model says same_requirement true -> groups merged, linked == 1 ---


def test_link_same_requirement_true_merges():
    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "equipment return",
                "task_b": "equipment return",
                "same_task": True,
                "contradiction": True,
                "summary": "diff",
            }
        )
    )
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["linked"] == 1
    assert len(new_groups) == 1


# --- model says same_task false -> unchanged ---


def test_link_same_requirement_false_unchanged():
    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "equipment return",
                "task_b": "401k enrollment",
                "same_task": False,
                "contradiction": False,
                "summary": "unrelated",
            }
        )
    )
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["linked"] == 0
    assert len(new_groups) == 2


# --- ModelUnreachableError on first call -> unchanged, one call made ---


def test_link_unreachable_on_first_call():
    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock(side_effect=ModelUnreachableError("offline"))
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert mock_gen.call_count == 1
    assert stats["linked"] == 0
    assert len(new_groups) == 2


# --- max_checks=1 with two candidates -> skipped == 1 ---


def test_link_max_checks_skipped():
    sta1 = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours.",
        "Employee_Handbook",
    )
    stb1 = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    sta2 = _station(
        "s3", "Badge Activation", "badge", "Activate your badge within 3 days.", "Employee_Handbook"
    )
    stb2 = _station(
        "s4",
        "Badge Setup",
        "badge",
        "Complete badge activation within 5 business days.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
        _make_group("g3", "Badge Activation", "badge", ["s3"]),
        _make_group("g4", "Badge Setup", "badge", ["s4"]),
    ]
    sbi = _make_sbi([sta1, stb1, sta2, stb2])
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "equipment return",
                "task_b": "equipment return",
                "same_task": True,
                "contradiction": True,
                "summary": "diff",
            }
        )
    )
    _, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen, max_checks=1)
    assert stats["candidates"] == 2
    assert stats["skipped"] == 1


# --- input groups not mutated ---


def test_link_input_groups_not_mutated():
    import copy

    sta = _station(
        "s1",
        "Return Equipment on Departure",
        "equipment_return",
        "Return all equipment within 24 hours.",
        "Employee_Handbook",
    )
    stb = _station(
        "s2",
        "Equipment Return",
        "equipment_return",
        "Equipment must be returned within a 48-hour return window.",
        "IT_Setup_Guide",
    )
    groups = [
        _make_group("g1", "Return Equipment on Departure", "equipment_return", ["s1"]),
        _make_group("g2", "Equipment Return", "equipment_return", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    original = copy.deepcopy(groups)
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "equipment return",
                "task_b": "equipment return",
                "same_task": True,
                "contradiction": True,
                "summary": "diff",
            }
        )
    )
    link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert groups == original


# ---------------------------------------------------------------------------
# link_conflicting_groups — 2FA vs 401k (same_task discrimination)
# ---------------------------------------------------------------------------


def test_link_2fa_accepted():
    """2FA pair with time constraints and similar names -> candidate found and linked."""
    sta = _station(
        "s1",
        "Configure Two-Factor Authentication",
        "2fa_setup",
        "Configure Two-Factor Authentication by end of Day 1.",
        "IT_Setup_Guide",
    )
    stb = _station(
        "s2",
        "Enable Two-Factor Authentication",
        "2fa_enrollment",
        "Enable Two-Factor Authentication within their first week.",
        "Security_Policy",
    )
    groups = [
        _make_group("g1", "Configure Two-Factor Authentication", "2fa_setup", ["s1"]),
        _make_group("g2", "Enable Two-Factor Authentication", "2fa_enrollment", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "2FA setup",
                "task_b": "2FA enrollment",
                "same_task": True,
                "contradiction": True,
                "summary": "Day 1 vs first week",
            }
        )
    )
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["linked"] == 1
    assert len(new_groups) == 1


def test_link_401k_rejected():
    """2FA vs 401k are different tasks -> same_task false -> not linked."""
    sta = _station(
        "s1",
        "Set Up Two-Factor Authentication",
        "2fa_setup",
        "Complete 2FA setup by end of Day 1.",
        "IT_Setup_Guide",
    )
    stb = _station(
        "s2",
        "Enroll in 401k",
        "401k_enrollment",
        "Complete 401k enrollment within your first week.",
        "Benefits_Guide",
    )
    groups = [
        _make_group("g1", "Set Up Two-Factor Authentication", "2fa_setup", ["s1"]),
        _make_group("g2", "Enroll in 401k", "401k_enrollment", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    mock_gen = MagicMock(
        return_value=json.dumps(
            {
                "task_a": "2FA setup",
                "task_b": "401k enrollment",
                "same_task": False,
                "contradiction": False,
                "summary": "unrelated tasks",
            }
        )
    )
    new_groups, stats = link_conflicting_groups(groups, sbi, generate_fn=mock_gen)
    assert stats["linked"] == 0
    assert len(new_groups) == 2


# ---------------------------------------------------------------------------
# merge_near_duplicates
# ---------------------------------------------------------------------------


def test_merge_near_duplicates_password_manager():
    """'Set Up Password Manager' in doc A merges with 'Set up Password Manager' in doc B."""
    sta = _station("s1", "Set Up Password Manager", "password_manager", "", "DocA")
    stb = _station("s2", "Set up Password Manager", "password_manager", "", "DocB")
    groups = [
        _make_group("g1", "Set Up Password Manager", "password_manager", ["s1"]),
        _make_group("g2", "Set up Password Manager", "password_manager", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    new_groups, count = merge_near_duplicates(groups, sbi)
    assert count == 1
    assert len(new_groups) == 1
    assert set(new_groups[0]["members"]) == {"s1", "s2"}


def test_merge_near_duplicates_schedule_book_1on1():
    """'Schedule 1:1 with Manager' merges with 'Book 1:1 Meetings with Manager'."""
    sta = _station("s1", "Schedule 1:1 with Manager", "one_on_one", "", "DocA")
    stb = _station("s2", "Book 1:1 Meetings with Manager", "manager_meetings", "", "DocB")
    groups = [
        _make_group("g1", "Schedule 1:1 with Manager", "one_on_one", ["s1"]),
        _make_group("g2", "Book 1:1 Meetings with Manager", "manager_meetings", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    new_groups, count = merge_near_duplicates(groups, sbi)
    assert count == 1
    assert len(new_groups) == 1
    assert set(new_groups[0]["members"]) == {"s1", "s2"}


def test_merge_near_duplicates_same_document_not_merged():
    """Same-document groups are never merged even with identical names."""
    sta = _station("s1", "Set Up Password Manager", "password_manager", "", "DocA")
    stb = _station("s2", "Set Up Password Manager", "password_manager", "", "DocA")
    groups = [
        _make_group("g1", "Set Up Password Manager", "password_manager", ["s1"]),
        _make_group("g2", "Set Up Password Manager", "password_manager", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    new_groups, count = merge_near_duplicates(groups, sbi)
    assert count == 0
    assert len(new_groups) == 2


def test_merge_near_duplicates_unrelated_not_merged():
    """Unrelated groups from different documents are not merged."""
    sta = _station("s1", "Set Up Password Manager", "password_manager", "", "DocA")
    stb = _station("s2", "Complete Benefits Enrollment", "benefits", "", "DocB")
    groups = [
        _make_group("g1", "Set Up Password Manager", "password_manager", ["s1"]),
        _make_group("g2", "Complete Benefits Enrollment", "benefits", ["s2"]),
    ]
    sbi = _make_sbi([sta, stb])
    new_groups, count = merge_near_duplicates(groups, sbi)
    assert count == 0
    assert len(new_groups) == 2
