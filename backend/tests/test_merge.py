"""Tests for backend/pipeline/merge.py.

No model calls; all data is in-memory fixtures.
"""

from __future__ import annotations

import pytest

from pipeline.merge import build_map, build_stations_by_id
from pipeline.validate import assert_valid_map

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_DOC_A = "IT_Setup_Guide.pdf"
_DOC_B = "Security_Policy.pdf"

_STATION_OK = {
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
}

_STATION_OK_B = {
    "name": "Complete 2FA enrollment",
    "line": "policies",  # different line from _STATION_OK
    "day": 5,
    "topic_key": "2fa_enrollment",
    "roles": ["All"],
    "tasks": ["Enroll in 2FA"],
    "quote": "New employees must complete 2FA enrollment within their first week.",
    "page": 1,
    "status": "ok",
    "review_reason": None,
    "match": 92,
}

_STATION_NEEDS_REVIEW = {
    "name": "Connect to Slack",
    "line": "tools",
    "day": 1,
    "topic_key": "slack_setup",
    "roles": ["All"],
    "tasks": ["Install Slack"],
    "quote": "Install Slack from slack.com/downloads.",
    "page": 2,
    "status": "needs_review",
    "review_reason": "Quote match low on page 2 (55%)",
    "match": 55,
}

_STATION_ENGINEER = {
    "name": "Request GitHub access",
    "line": "tools",
    "day": 5,
    "topic_key": "github_access",
    "roles": ["Engineer"],
    "tasks": ["Create GitHub account", "Request repo access"],
    "quote": "Request GitHub access for the repositories listed.",
    "page": 2,
    "status": "ok",
    "review_reason": None,
    "match": 88,
}


def _make_doc_results(*station_lists):
    """Build a list of DocExtractionResult dicts from station lists."""
    docs = [_DOC_A, _DOC_B]
    result = []
    for i, stations in enumerate(station_lists):
        result.append(
            {
                "filename": docs[i] if i < len(docs) else f"doc{i}.pdf",
                "status": "ok",
                "stations": stations,
            }
        )
    return result


def _provider():
    return {"provider": "ollama", "model": "granite3.3:8b"}


# ---------------------------------------------------------------------------
# 1. Two docs same group → one station with 2 sources
# ---------------------------------------------------------------------------


def test_two_docs_same_group():
    doc_results = _make_doc_results([_STATION_OK], [_STATION_OK_B])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "Set up Two-Factor Authentication",
            "line": "tools",
            "members": ["d0s0", "d1s0"],
        }
    ]

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)
    assert_valid_map(map_data)

    stations = map_data["stations"]
    assert len(stations) == 1
    station = stations[0]
    assert len(station["sources"]) == 2
    docs_in_sources = {s["doc"] for s in station["sources"]}
    assert docs_in_sources == {_DOC_A, _DOC_B}


# ---------------------------------------------------------------------------
# 2. Different line from another doc → interchange
# ---------------------------------------------------------------------------


def test_interchange_from_different_doc_different_line():
    """Station from doc B has a different line → interchange."""
    doc_results = _make_doc_results([_STATION_OK], [_STATION_OK_B])
    stations_by_id = build_stations_by_id(doc_results)

    # d0s0 is "tools", d1s0 is "policies" → interchange
    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "Set up 2FA",
            "line": "tools",
            "members": ["d0s0", "d1s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    station = map_data["stations"][0]
    # lines should contain both "tools" and "policies"
    assert "tools" in station["lines"]
    assert "policies" in station["lines"]
    assert len(station["lines"]) == 2


# ---------------------------------------------------------------------------
# 3. Same-doc members do NOT create an interchange
# ---------------------------------------------------------------------------


def test_same_doc_no_interchange():
    """Two stations from the same doc with different lines do not create interchange."""
    station_b_same_doc = dict(_STATION_OK_B)  # line = "policies"
    # Both in the same doc
    doc_results = [
        {
            "filename": _DOC_A,
            "status": "ok",
            "stations": [_STATION_OK, station_b_same_doc],
        }
    ]
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_group",
            "name": "2FA group",
            "line": "tools",
            "members": ["d0s0", "d0s1"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    station = map_data["stations"][0]
    # Only group line should be present (same doc members don't trigger interchange)
    assert station["lines"] == ["tools"]


# ---------------------------------------------------------------------------
# 4. roles "All" wins
# ---------------------------------------------------------------------------


def test_roles_all_wins():
    station_eng = dict(_STATION_ENGINEER)  # roles = ["Engineer"]
    station_all = dict(_STATION_OK)  # roles = ["All"]
    doc_results = _make_doc_results([station_all, station_eng])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "tools_group",
            "name": "Tools group",
            "line": "tools",
            "members": ["d0s0", "d0s1"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    assert map_data["stations"][0]["roles"] == ["All"]


# ---------------------------------------------------------------------------
# 5. day = minimum
# ---------------------------------------------------------------------------


def test_day_minimum():
    station_day5 = dict(_STATION_OK_B)  # day = 5
    station_day1 = dict(_STATION_OK)  # day = 1
    doc_results = _make_doc_results([station_day1], [station_day5])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "2FA",
            "line": "tools",
            "members": ["d0s0", "d1s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    assert map_data["stations"][0]["day"] == 1


# ---------------------------------------------------------------------------
# 6. needs_review propagates with reasons
# ---------------------------------------------------------------------------


def test_needs_review_propagates():
    doc_results = _make_doc_results([_STATION_NEEDS_REVIEW])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "slack_setup",
            "name": "Connect to Slack",
            "line": "tools",
            "members": ["d0s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    station = map_data["stations"][0]
    assert station["status"] == "needs_review"
    assert station["review_reason"] is not None
    assert "55%" in station["review_reason"]


# ---------------------------------------------------------------------------
# 7. More than 20 groups → 20 kept, dropped filled
# ---------------------------------------------------------------------------


def test_more_than_20_groups_absorbed():
    """When groups > 20, overflow groups are absorbed into kept stations (not dropped)."""
    # Build 25 stations all in doc A
    stations = []
    for i in range(25):
        stations.append(
            {
                "name": f"Task {i}",
                "line": "tools",
                "day": i + 1 if i < 14 else 14,
                "topic_key": f"task_{i}",
                "roles": ["All"],
                "tasks": [f"Do task {i}"],
                "quote": f"Complete task {i} as described.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 90,
            }
        )
    doc_results = [{"filename": _DOC_A, "status": "ok", "stations": stations}]
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": f"task_{i}",
            "name": f"Task {i}",
            "line": "tools",
            "members": [f"d0s{i}"],
        }
        for i in range(25)
    ]

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    assert len(map_data["stations"]) == 20
    # 5 overflow groups are absorbed, nothing dropped
    assert len(dropped) == 0
    assert len(absorbed) == 5
    # Every absorbed entry has name and into
    for entry in absorbed:
        assert "name" in entry
        assert "into" in entry
    assert_valid_map(map_data)


# ---------------------------------------------------------------------------
# 8. Output passes assert_valid_map
# ---------------------------------------------------------------------------


def test_output_passes_assert_valid_map():
    doc_results = _make_doc_results([_STATION_OK], [_STATION_OK_B])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "Set up Two-Factor Authentication",
            "line": "tools",
            "members": ["d0s0", "d1s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    assert_valid_map(map_data)


# ---------------------------------------------------------------------------
# 9. _rank_groups: 2-doc group with day 14 beats single-doc groups with day 1;
#    needs_review single-doc group ranks after ok single-doc group.
# ---------------------------------------------------------------------------


def test_rank_groups_multi_doc_wins():
    """A 2-document group (even with day 14) ranks before single-doc groups.

    Groups:
      - g0: multi-doc (DOC_A + DOC_B), day 14, ok            → rank 0 (multi-doc wins)
      - g1..g20: single-doc DOC_A, day 1, ok / needs_review
        * g1-g19: 19 ok single-doc groups (day 1)
        * g20: needs_review single-doc group (day 1)            → rank last of single-doc
    """
    from pipeline.merge import _rank_groups, build_stations_by_id

    # Build 22 stations in doc A (indices 0..21) + 1 station in doc B (index 0)
    stations_a = []
    for i in range(22):
        status = "needs_review" if i == 21 else "ok"
        stations_a.append(
            {
                "name": f"Task A{i}",
                "line": "tools",
                "day": 1,
                "topic_key": f"task_a{i}",
                "roles": ["All"],
                "tasks": [f"Do A{i}"],
                "quote": f"Complete task A{i}.",
                "page": 1,
                "status": status,
                "review_reason": "Low match" if status == "needs_review" else None,
                "match": 55 if status == "needs_review" else 90,
            }
        )

    station_b = {
        "name": "Task B0",
        "line": "tools",
        "day": 14,
        "topic_key": "task_b0",
        "roles": ["All"],
        "tasks": ["Do B0"],
        "quote": "Complete task B0.",
        "page": 1,
        "status": "ok",
        "review_reason": None,
        "match": 90,
    }

    doc_results = [
        {"filename": _DOC_A, "status": "ok", "stations": stations_a},
        {"filename": _DOC_B, "status": "ok", "stations": [station_b]},
    ]
    stations_by_id = build_stations_by_id(doc_results)

    # Build 22 groups:
    #   g_multi: members d0s0 (doc A, day 1) + d1s0 (doc B, day 14)
    #   g1..g20: single-doc, day 1, ok
    #   g_review: single-doc, day 1, needs_review  (d0s21)
    groups = [
        {
            "topic_key": "multi_doc_group",
            "name": "Multi Doc Group",
            "line": "tools",
            "members": ["d0s0", "d1s0"],  # 2 different docs, min day will be 1
        }
    ]
    for i in range(1, 21):
        groups.append(
            {
                "topic_key": f"task_a{i}",
                "name": f"Task A{i}",
                "line": "tools",
                "members": [f"d0s{i}"],
            }
        )
    groups.append(
        {
            "topic_key": "task_a21",
            "name": "Task A21 needs review",
            "line": "tools",
            "members": ["d0s21"],
        }
    )

    ranked = _rank_groups(groups, stations_by_id)

    assert len(ranked) == 22
    # The multi-doc group must be first
    assert ranked[0]["topic_key"] == "multi_doc_group"
    # The needs_review group must come after all ok single-doc groups
    review_idx = next(i for i, g in enumerate(ranked) if g["topic_key"] == "task_a21")
    ok_indices = [
        i
        for i, g in enumerate(ranked)
        if g["topic_key"] != "multi_doc_group" and g["topic_key"] != "task_a21"
    ]
    assert all(review_idx > idx for idx in ok_indices)


# ---------------------------------------------------------------------------
# 10. _merge_tasks drops near-duplicate tasks via fuzzy matching
# ---------------------------------------------------------------------------


def test_merge_tasks_fuzzy_dedup():
    """Tasks that are paraphrases of each other (token_set_ratio >= 85) should be
    de-duplicated, keeping only the first occurrence."""
    from pipeline.merge import _merge_tasks

    task_a = "Post a brief self-introduction in the #introductions Slack channel"
    task_b = "Post a self-introduction in #introductions"

    result = _merge_tasks([[task_a, task_b]])
    assert len(result) == 1
    assert result[0] == task_a


# ---------------------------------------------------------------------------
# 11. make_label
# ---------------------------------------------------------------------------


def test_make_label_good_label_kept():
    """A well-formed label is returned capitalised, unchanged."""
    from pipeline.merge import make_label

    assert make_label("VPN setup", "Set up VPN") == "VPN setup"


def test_make_label_capitalises_first_letter():
    """make_label capitalises the first letter of a good label."""
    from pipeline.merge import make_label

    assert make_label("vpn setup", "Set up VPN") == "Vpn setup"


def test_make_label_none_security_awareness():
    """None + 'Complete Security Awareness Training' -> fallback fits in 22 chars."""
    from pipeline.merge import make_label

    result = make_label(None, "Complete Security Awareness Training")
    assert result == "Security Awareness"
    assert len(result) <= 22


def test_make_label_request_github_access():
    """'Request GitHub Access (Engineers)' -> 'GitHub Access'."""
    from pipeline.merge import make_label

    result = make_label(None, "Request GitHub Access (Engineers)")
    assert result == "GitHub Access"


def test_make_label_long_label_falls_back():
    """A label longer than 22 chars falls back to the name-derivation rule."""
    from pipeline.merge import make_label

    long_label = "A" * 30  # 30-char label
    result = make_label(long_label, "Set up VPN")
    # Must have used the name rule; "VPN" comes from dropping verb "Set up"
    assert result == "VPN"
    assert len(result) <= 22


def test_make_label_none_label_passthrough():
    """None label for a simple name just returns the name words capitalised."""
    from pipeline.merge import make_label

    result = make_label(None, "meet your mentor")
    assert result == "Mentor"


# ---------------------------------------------------------------------------
# 12. Merged station carries the group label
# ---------------------------------------------------------------------------


def test_merged_station_carries_group_label():
    """A merged group with a label propagates it to the map station."""
    doc_results = _make_doc_results([_STATION_OK], [_STATION_OK_B])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "Set up Two-Factor Authentication",
            "label": "2FA setup",
            "line": "tools",
            "members": ["d0s0", "d1s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    station = map_data["stations"][0]
    assert station["label"] == "2FA setup"


# ---------------------------------------------------------------------------
# 13. Single-member group carries member label
# ---------------------------------------------------------------------------


def test_single_member_carries_member_label():
    """A single-member group uses the member's label."""
    station_with_label = dict(_STATION_OK)
    station_with_label["label"] = "2FA"
    doc_results = _make_doc_results([station_with_label])
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": "2fa_setup",
            "name": "Set up 2FA",
            "line": "tools",
            "members": ["d0s0"],
        }
    ]

    map_data, _, _absorbed = build_map(groups, stations_by_id, _provider)
    station = map_data["stations"][0]
    assert station["label"] == "2FA"


# ---------------------------------------------------------------------------
# 14. 25 groups → 20 stations, 5 absorbed, nothing dropped
# ---------------------------------------------------------------------------


def test_25_groups_nothing_dropped():
    """25 groups → exactly 20 stations, 5 absorbed, dropped is empty."""
    stations = []
    for i in range(25):
        stations.append(
            {
                "name": f"Task {i}",
                "line": "tools",
                "day": i + 1 if i < 14 else 14,
                "topic_key": f"task_{i}",
                "roles": ["All"],
                "tasks": [f"Do task {i}"],
                "quote": f"Complete task {i}.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 90,
            }
        )
    doc_results = [{"filename": _DOC_A, "status": "ok", "stations": stations}]
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {"topic_key": f"task_{i}", "name": f"Task {i}", "line": "tools", "members": [f"d0s{i}"]}
        for i in range(25)
    ]

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    assert len(map_data["stations"]) == 20
    assert len(dropped) == 0
    assert len(absorbed) == 5
    assert_valid_map(map_data)


# ---------------------------------------------------------------------------
# 15. HR Orientation (people line) goes into a people-line host, not tools
# ---------------------------------------------------------------------------


def test_hr_orientation_absorbed_into_people_line():
    """An overflow 'Attend HR Orientation' (people) is absorbed into a people station."""
    # Build 20 kept groups: first is people line, rest are tools
    kept_stations = [
        {
            "name": "Meet Onboarding Buddy",
            "line": "people",
            "day": 1,
            "topic_key": "onboarding_buddy",
            "roles": ["All"],
            "tasks": ["Schedule intro call"],
            "quote": "Meet your onboarding buddy on day 1.",
            "page": 1,
            "status": "ok",
            "review_reason": None,
            "match": 90,
        }
    ]
    for i in range(19):
        kept_stations.append(
            {
                "name": f"Tools Task {i}",
                "line": "tools",
                "day": 2,
                "topic_key": f"tools_task_{i}",
                "roles": ["All"],
                "tasks": [f"Tools step {i}"],
                "quote": f"Set up tools step {i}.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 90,
            }
        )
    # Overflow station: HR orientation, people line
    overflow_station = {
        "name": "Attend HR Orientation",
        "line": "people",
        "day": 10,
        "topic_key": "hr_orientation",
        "roles": ["All"],
        "tasks": ["Fill in HR forms"],
        "quote": "Attend HR orientation on day 1.",
        "page": 2,
        "status": "ok",
        "review_reason": None,
        "match": 88,
    }
    all_stations = kept_stations + [overflow_station]
    doc_results = [{"filename": _DOC_A, "status": "ok", "stations": all_stations}]
    stations_by_id = build_stations_by_id(doc_results)

    # 21 groups: first 20 become kept stations, last is overflow
    groups = []
    for i, st in enumerate(all_stations):
        groups.append(
            {
                "topic_key": st["topic_key"],
                "name": st["name"],
                "line": st["line"],
                "members": [f"d0s{i}"],
            }
        )

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    assert len(map_data["stations"]) == 20
    assert len(dropped) == 0
    assert len(absorbed) == 1

    # The HR orientation must have been absorbed into a people-line station
    hr_entry = absorbed[0]
    assert hr_entry["name"] == "Attend HR Orientation"
    host_station = next(s for s in map_data["stations"] if s["id"] == hr_entry["into"])
    assert (
        host_station["line"] == "people"
    ), f"Expected people-line host, got {host_station['line']}"
    assert_valid_map(map_data)


# ---------------------------------------------------------------------------
# 16. Host tasks never exceed 8 and sources never exceed 6
# ---------------------------------------------------------------------------


def test_host_tasks_and_sources_caps():
    """After absorption, no station has more than 8 tasks or 6 sources."""
    # Build a kept station that already has 7 tasks (at the limit - 1)
    tasks_7 = [f"Task step {j}" for j in range(7)]
    kept_st = {
        "name": "Big Station",
        "line": "tools",
        "day": 1,
        "topic_key": "big_station",
        "roles": ["All"],
        "tasks": tasks_7,
        "quote": "Big station quote.",
        "page": 1,
        "status": "ok",
        "review_reason": None,
        "match": 90,
    }
    # Fill 19 more kept stations (simple, 1 task each)
    kept_stations = [kept_st]
    for i in range(19):
        kept_stations.append(
            {
                "name": f"Other {i}",
                "line": "people",
                "day": 2,
                "topic_key": f"other_{i}",
                "roles": ["All"],
                "tasks": [f"Other step {i}"],
                "quote": f"Other {i}.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 90,
            }
        )
    # Overflow: tools line (matches big_station line)
    overflow_st = {
        "name": "Extra Tools Task",
        "line": "tools",
        "day": 1,
        "topic_key": "extra_tools",
        "roles": ["All"],
        "tasks": ["Extra step A", "Extra step B", "Extra step C"],
        "quote": "Extra tools task quote.",
        "page": 2,
        "status": "ok",
        "review_reason": None,
        "match": 88,
    }
    all_stations = kept_stations + [overflow_st]
    doc_results = [{"filename": _DOC_A, "status": "ok", "stations": all_stations}]
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": st["topic_key"],
            "name": st["name"],
            "line": st["line"],
            "members": [f"d0s{i}"],
        }
        for i, st in enumerate(all_stations)
    ]

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    for station in map_data["stations"]:
        assert len(station["tasks"]) <= 8, f"Station {station['id']} has too many tasks"
        assert len(station["sources"]) <= 6, f"Station {station['id']} has too many sources"
    assert_valid_map(map_data)


# ---------------------------------------------------------------------------
# 17. When every host is full, overflow lands in dropped
# ---------------------------------------------------------------------------


def test_overflow_dropped_when_all_hosts_full():
    """When all 20 kept stations already have 8 tasks, overflow is dropped."""
    # 20 kept stations each with 8 tasks (fully loaded)
    kept_stations = []
    for i in range(20):
        kept_stations.append(
            {
                "name": f"Full Station {i}",
                "line": "tools",
                "day": 1,
                "topic_key": f"full_{i}",
                "roles": ["All"],
                # Clearly different tasks, so fuzzy de-duplication keeps all 8.
                "tasks": [
                    f"{w} {i}"
                    for w in (
                        "Laptop pickup",
                        "Badge photo",
                        "Payroll form",
                        "Desk booking",
                        "Parking permit",
                        "Locker key",
                        "Coffee chat",
                        "Wiki tour",
                    )
                ],
                "quote": f"Full station {i}.",
                "page": 1,
                "status": "ok",
                "review_reason": None,
                "match": 90,
            }
        )
    # One overflow group
    overflow_st = {
        "name": "Overflow Task",
        "line": "tools",
        "day": 1,
        "topic_key": "overflow_task",
        "roles": ["All"],
        "tasks": ["Overflow step"],
        "quote": "Overflow quote.",
        "page": 2,
        "status": "ok",
        "review_reason": None,
        "match": 88,
    }
    all_stations = kept_stations + [overflow_st]
    doc_results = [{"filename": _DOC_A, "status": "ok", "stations": all_stations}]
    stations_by_id = build_stations_by_id(doc_results)

    groups = [
        {
            "topic_key": st["topic_key"],
            "name": st["name"],
            "line": st["line"],
            "members": [f"d0s{i}"],
        }
        for i, st in enumerate(all_stations)
    ]

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    assert len(dropped) == 1
    assert dropped[0] == "Overflow Task"
    assert len(absorbed) == 0
    assert_valid_map(map_data)


@pytest.mark.parametrize(
    ("label", "name", "expected"),
    [
        ("Account and Set", "Activate Account and Set Up Two-Factor Authentication", "Two-Factor"),
        ("Designers: Request", "Designers: Request Figma Seat", "Figma Seat"),
        (None, "Sales: Get CRM Account Provisioned", "CRM Account"),
        (None, "Collect Laptop and Verify Username", "Laptop"),
        (
            "GitHub Access",
            "Request GitHub Access and Set Up Development Environment",
            "GitHub Access",
        ),
    ],
)
def test_make_label_cleans_role_prefixes_and_joined_tasks(label, name, expected):
    from pipeline.merge import make_label

    assert make_label(label, name) == expected


# ---------------------------------------------------------------------------
# 18. Overflow group prefers host from the same document
# ---------------------------------------------------------------------------


def test_overflow_prefers_host_from_same_document():
    """'Understand Leave Policy' (Benefits_Overview.pdf) is folded into
    'Complete Benefits Enrollment' (Benefits_Overview.pdf source) rather than
    'Complete Security Awareness Training' (Employee_Handbook + Security_Policy).
    Both candidates are on the policies line.
    """
    _DOC_BENEFITS = "Benefits_Overview.pdf"
    _DOC_HANDBOOK = "Employee_Handbook.pdf"
    _DOC_SECURITY = "Security_Policy.pdf"

    # Kept station 1: security training — sources from two other PDFs
    security_st = {
        "name": "Complete Security Awareness Training",
        "line": "policies",
        "day": 3,
        "topic_key": "security_awareness_training",
        "roles": ["All"],
        "tasks": ["Read security policy", "Sign acknowledgement"],
        "quote": "Complete security awareness training in your first week.",
        "page": 1,
        "status": "ok",
        "review_reason": None,
        "match": 90,
    }

    # Kept station 2: benefits enrollment — source from Benefits_Overview.pdf
    benefits_st = {
        "name": "Complete Benefits Enrollment",
        "line": "policies",
        "day": 5,
        "topic_key": "benefits_enrollment",
        "roles": ["All"],
        "tasks": ["Choose health plan", "Submit enrollment form"],
        "quote": "Complete your benefits enrollment by the end of week 1.",
        "page": 2,
        "status": "ok",
        "review_reason": None,
        "match": 92,
    }

    # 18 filler kept stations (tools line, 3 tasks each so they rank before
    # leave_policy which has 2 tasks) so total kept == 20
    filler_stations = [
        {
            "name": f"Tools Task {i}",
            "line": "tools",
            "day": 2,
            "topic_key": f"tools_task_{i}",
            "roles": ["All"],
            "tasks": [f"Tools step {i} A", f"Tools step {i} B", f"Tools step {i} C"],
            "quote": f"Set up tools step {i}.",
            "page": 1,
            "status": "ok",
            "review_reason": None,
            "match": 90,
        }
        for i in range(18)
    ]

    # Overflow station: leave policy, comes from Benefits_Overview.pdf
    leave_st = {
        "name": "Understand Leave Policy",
        "line": "policies",
        "day": 7,
        "topic_key": "leave_policy",
        "roles": ["All"],
        "tasks": ["Read leave policy", "Know PTO balance"],
        "quote": "Review the leave policy in the Benefits Overview.",
        "page": 3,
        "status": "ok",
        "review_reason": None,
        "match": 88,
    }

    # Doc layout:
    #   doc0 (Employee_Handbook.pdf)  → security_st  (index 0)
    #   doc1 (Security_Policy.pdf)    → security_st duplicate source (index 0)
    #   doc2 (Benefits_Overview.pdf)  → benefits_st (index 0), leave_st (index 1)
    doc_results = [
        {"filename": _DOC_HANDBOOK, "status": "ok", "stations": [security_st]},
        {"filename": _DOC_SECURITY, "status": "ok", "stations": [security_st]},
        {
            "filename": _DOC_BENEFITS,
            "status": "ok",
            "stations": [benefits_st] + filler_stations + [leave_st],
        },
    ]
    stations_by_id = build_stations_by_id(doc_results)

    # Groups: security uses members from doc0 + doc1; benefits + fillers from doc2
    groups = [
        {
            "topic_key": "security_awareness_training",
            "name": "Complete Security Awareness Training",
            "line": "policies",
            "members": ["d0s0", "d1s0"],  # Employee_Handbook + Security_Policy
        },
        {
            "topic_key": "benefits_enrollment",
            "name": "Complete Benefits Enrollment",
            "line": "policies",
            "members": ["d2s0"],  # Benefits_Overview
        },
    ]
    # 18 filler groups (tools, doc2 stations d2s1..d2s18)
    for i in range(18):
        groups.append(
            {
                "topic_key": f"tools_task_{i}",
                "name": f"Tools Task {i}",
                "line": "tools",
                "members": [f"d2s{i + 1}"],
            }
        )
    # Overflow group: leave policy (doc2, station index 19)
    groups.append(
        {
            "topic_key": "leave_policy",
            "name": "Understand Leave Policy",
            "line": "policies",
            "members": ["d2s19"],  # Benefits_Overview
        }
    )

    map_data, dropped, absorbed = build_map(groups, stations_by_id, _provider)

    assert len(map_data["stations"]) == 20
    assert len(dropped) == 0
    assert len(absorbed) == 1

    leave_entry = absorbed[0]
    assert leave_entry["name"] == "Understand Leave Policy"
    host_station = next(s for s in map_data["stations"] if s["id"] == leave_entry["into"])
    assert (
        host_station["name"] == "Complete Benefits Enrollment"
    ), f"Expected 'Complete Benefits Enrollment' but got '{host_station['name']}'"
    assert_valid_map(map_data)
