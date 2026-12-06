"""Tests for pipeline/owners.py — model is always mocked."""

from __future__ import annotations

import copy
import json

from pipeline.llm import ModelUnreachableError
from pipeline.owners import OWNERS, assign_owners, rule_owner
from pipeline.validate import assert_valid_map

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_station(
    sid: str = "s1",
    name: str = "Test Station",
    line: str = "tools",
    tasks: list[str] | None = None,
    quotes: list[str] | None = None,
) -> dict:
    if tasks is None:
        tasks = ["Do the thing"]
    sources = []
    for q in quotes or ["Some relevant text."]:
        sources.append({"doc": "guide.pdf", "page": 1, "quote": q, "match": None})
    return {
        "id": sid,
        "name": name,
        "line": line,
        "lines": [line],
        "day": 1,
        "topic_key": "topic_one",
        "roles": ["All"],
        "tasks": tasks,
        "sources": sources,
        "status": "ok",
        "review_reason": None,
        "conflict": None,
    }


def _fake_gen(owners_map: dict[str, str]):
    """Return a generate_fn that answers per-station prompts.

    *owners_map* maps station name to owner string.  The function looks for the
    station name in the prompt to pick the right owner.
    """

    def _gen(prompt, *, system=None, json_schema=None):
        for name, owner in owners_map.items():
            if name in prompt:
                return json.dumps({"reason": "matched by name", "owner": owner})
        # Fallback: return an invalid response so rule is used
        return json.dumps({"reason": "unknown", "owner": "UNKNOWN"})

    return _gen


def _minimal_map(stations: list[dict] | None = None) -> dict:
    """Build a minimal valid map for schema-validation tests."""
    if stations is None:
        stations = [
            {
                "id": "s1",
                "name": "Setup laptop",
                "line": "tools",
                "lines": ["tools"],
                "day": 1,
                "topic_key": "setup_laptop",
                "roles": ["All"],
                "tasks": ["Unbox and configure the laptop"],
                "sources": [
                    {
                        "doc": "IT_Setup_Guide.pdf",
                        "page": 1,
                        "quote": "Unbox and configure your laptop on day one.",
                        "match": None,
                    }
                ],
                "status": "ok",
                "review_reason": None,
                "conflict": None,
            }
        ]
    return {
        "version": 1,
        "title": "Onboarding Map",
        "lines": [
            {"id": "tools", "name": "Tools", "color": "#2457D6"},
            {"id": "people", "name": "People", "color": "#C2480A"},
            {"id": "policies", "name": "Policies", "color": "#0B7D6E"},
        ],
        "stations": stations,
        "meta": {
            "provider": "ollama",
            "model": "m",
            "generated_at": "x",
            "sample": False,
        },
    }


# ---------------------------------------------------------------------------
# rule_owner tests
# ---------------------------------------------------------------------------


def test_rule_owner_buddy_in_name():
    s = _make_station(name="Buddy introduces team")
    assert rule_owner(s) == "Buddy"


def test_rule_owner_buddy_in_task():
    s = _make_station(tasks=["Meet your buddy for coffee"])
    assert rule_owner(s) == "Buddy"


def test_rule_owner_buddy_in_quote():
    s = _make_station(quotes=["Your onboarding buddy will help you settle in."])
    assert rule_owner(s) == "Buddy"


def test_rule_owner_manager():
    s = _make_station(name="Set role goals with your manager")
    assert rule_owner(s) == "Manager"


def test_rule_owner_password_manager_not_manager():
    # "password manager" should NOT match the manager rule → falls through to IT
    s = _make_station(name="Install password manager", tasks=["Set up 1Password"])
    # "password" is an IT keyword, so we expect IT (not Manager)
    assert rule_owner(s) == "IT"


def test_rule_owner_laptop():
    s = _make_station(name="Configure laptop", line="people")
    assert rule_owner(s) == "IT"


def test_rule_owner_okta():
    s = _make_station(tasks=["Set up Okta account"])
    assert rule_owner(s) == "IT"


def test_rule_owner_vpn():
    s = _make_station(tasks=["Connect to VPN"])
    assert rule_owner(s) == "IT"


def test_rule_owner_2fa():
    s = _make_station(tasks=["Enable 2FA on your account"])
    assert rule_owner(s) == "IT"


def test_rule_owner_github():
    s = _make_station(tasks=["Create a GitHub account"])
    assert rule_owner(s) == "IT"


def test_rule_owner_it_helpdesk():
    s = _make_station(quotes=["Contact IT helpdesk for any issues."])
    assert rule_owner(s) == "IT"


def test_rule_owner_line_fallback_tools():
    s = _make_station(line="tools")
    assert rule_owner(s) == "IT"


def test_rule_owner_line_fallback_people():
    s = _make_station(name="Meet the team", line="people")
    assert rule_owner(s) == "Manager"


def test_rule_owner_line_fallback_policies():
    s = _make_station(name="Read employee handbook", line="policies")
    assert rule_owner(s) == "HR"


# ---------------------------------------------------------------------------
# assign_owners — model covers some stations
# ---------------------------------------------------------------------------


def test_assign_owners_partial_model_coverage():
    """Model answers 2 of 3 stations; the third (name not in map) falls back to rule."""
    s1 = _make_station("id1", "Meet buddy", line="people")
    s2 = _make_station("id2", "Set up laptop", line="tools")
    s3 = _make_station("id3", "Review handbook", line="policies")
    map_data = _minimal_map([s1, s2, s3])

    # "Review handbook" is not in owners_map → _fake_gen returns UNKNOWN → rule
    gen = _fake_gen({"Meet buddy": "Buddy", "Set up laptop": "IT"})
    result, stats = assign_owners(map_data, generate_fn=gen)

    owners_by_id = {s["id"]: s["owner"] for s in result["stations"]}
    assert owners_by_id["id1"] == "Buddy"
    assert owners_by_id["id2"] == "IT"
    assert owners_by_id["id3"] == "HR"  # rule fallback (policies line)
    assert stats["by_model"] == 2
    assert stats["by_rule"] == 1


def test_assign_owners_invalid_owner_falls_back_to_rule():
    """Invalid owner on every attempt → rule fallback; model called twice for that station."""
    s1 = _make_station("id1", "Review handbook", line="policies")
    map_data = _minimal_map([s1])

    call_count = 0

    def _always_invalid(prompt, *, system=None, json_schema=None):
        nonlocal call_count
        call_count += 1
        return json.dumps({"reason": "bad", "owner": "INVALID_OWNER"})

    result, stats = assign_owners(map_data, generate_fn=_always_invalid)

    assert result["stations"][0]["owner"] == "HR"  # policies line → HR
    assert stats["by_model"] == 0
    assert stats["by_rule"] == 1
    assert call_count == 2


# ---------------------------------------------------------------------------
# assign_owners — model unreachable
# ---------------------------------------------------------------------------


def test_assign_owners_model_unreachable_all_by_rule():
    """ModelUnreachableError on first call → all stations by rule, model called exactly once."""
    call_count = 0

    def _raises(prompt, *, system=None, json_schema=None):
        nonlocal call_count
        call_count += 1
        raise ModelUnreachableError("offline")

    s1 = _make_station("id1", "Set up laptop", line="tools")
    s2 = _make_station("id2", "Review policies", line="policies")
    map_data = _minimal_map([s1, s2])

    result, stats = assign_owners(map_data, generate_fn=_raises)

    assert all(s["owner"] in OWNERS for s in result["stations"])
    assert stats["by_model"] == 0
    assert stats["by_rule"] == 2
    assert call_count == 1


# ---------------------------------------------------------------------------
# assign_owners — junk response twice
# ---------------------------------------------------------------------------


def test_assign_owners_junk_twice_all_by_rule():
    """Two unparseable responses for a station → rule used, model called twice for that station."""
    call_count = 0

    def _junk(prompt, *, system=None, json_schema=None):
        nonlocal call_count
        call_count += 1
        return "this is not json at all!!!"

    s1 = _make_station("id1", "Set up Okta", line="tools")
    map_data = _minimal_map([s1])

    result, stats = assign_owners(map_data, generate_fn=_junk)

    assert result["stations"][0]["owner"] == "IT"  # "okta" IT keyword
    assert stats["by_model"] == 0
    assert stats["by_rule"] == 1
    assert call_count == 2


# ---------------------------------------------------------------------------
# assign_owners — schema validation
# ---------------------------------------------------------------------------


def test_assign_owners_result_validates_against_schema():
    """Result with owner fields added must pass assert_valid_map."""
    s1 = _make_station("id1", "Set up laptop", line="tools")
    map_data = _minimal_map([s1])

    gen = _fake_gen({"Set up laptop": "IT"})
    result, _ = assign_owners(map_data, generate_fn=gen)

    # assert_valid_map should not raise
    assert_valid_map(result)


# ---------------------------------------------------------------------------
# assign_owners — input not mutated
# ---------------------------------------------------------------------------


def test_assign_owners_does_not_mutate_input():
    s1 = _make_station("id1", "Set up laptop", line="tools")
    map_data = _minimal_map([s1])
    original = copy.deepcopy(map_data)

    gen = _fake_gen({"Set up laptop": "IT"})
    assign_owners(map_data, generate_fn=gen)

    assert map_data == original
