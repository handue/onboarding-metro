"""Build the final MapData from consolidation groups and per-document stations.

Merge rule (single source of truth)
------------------------------------
One map station per group.

- id        : group topic_key; if two groups share the same topic_key, the
              second gets a ``_2`` suffix (and so on).
- name, line: taken from the group.
- lines     : starts with the group line; for each member from a DIFFERENT
              document that was extracted on a different line, that line is
              added.  More than one line in the array means the station is an
              interchange.
- sources   : one entry per member (doc, page, quote, match computed by
              quote_match against the parsed text).  Deduplicated by
              (doc, page, quote).  At most 6; ordered by doc name.
- day       : smallest member day.
- roles     : union of all member roles.  If any member has ["All"], the
              result is ["All"].
- tasks     : union of member task lists (order preserved, case-insensitive
              dedup), at most 8.
- status    : ``needs_review`` if any member has status ``needs_review``
              (review_reason joined with "; ").  ``ok`` otherwise.
              ``conflict`` is left null here; conflicts.py fills it in later.
- Overflow  : if there are more than 20 groups, overflow groups are absorbed
              into the most related kept station (by line, shared significant
              words, and fuzzy name similarity) rather than being dropped.
              A host station can carry at most 8 tasks and 6 sources.  Only
              when every kept station is already full (8 tasks) does an
              overflow group land in ``dropped``.  The 20-station cap no
              longer silently drops tasks.

Public API
----------
build_map(groups, stations_by_id, provider_info, [page_texts_by_doc]) -> MapData
    Pure function.  Builds and returns a MapData dict (no model calls).

The result is validated with ``assert_valid_map`` before being returned.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from rapidfuzz import fuzz
from rapidfuzz.fuzz import token_set_ratio

from pipeline.conflicts import _significant_words
from pipeline.match import quote_match
from pipeline.validate import assert_valid_map

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_LINE_COLORS = {
    "tools": "#2457D6",
    "people": "#C2480A",
    "policies": "#0B7D6E",
}
_LINE_NAMES = {
    "tools": "Tools",
    "people": "People",
    "policies": "Policies",
}
_VALID_LINES = {"tools", "people", "policies"}
_VALID_ROLES = {"All", "Engineer", "Sales", "Designer"}
_MAX_STATIONS = 20
_MAX_SOURCES = 6
_MAX_TASKS = 8

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_LEADING_VERBS = re.compile(
    r"^(complete|set up|setup|request|attend|read|sign|review|submit|enroll in|join|meet|book"
    r"|schedule|follow|understand|use|collect|activate|install|connect to|provision|return"
    r"|get|configure)\s+",
    re.IGNORECASE,
)
_ROLE_PREFIX = re.compile(r"^(engineers?|designers?|sales)\s*:\s*", re.IGNORECASE)
_GENERIC_NOUNS = {"account", "accounts", "access", "software", "tools", "setup"}
_PARENS = re.compile(r"\s*\([^)]*\)")


_LEAD_FILLERS = {"and", "the", "your", "a", "an", "to", "up"}
_TAIL_JOINERS = {"and", "in", "with", "to", "for", "of", "on", "the", "a", "by", "your"}


def make_label(label: str | None, name: str) -> str:
    """Return a short map label (at most 22 chars, capitalised).

    If *label* is provided and non-empty and at most 22 characters after
    stripping, it is returned as-is (first letter capitalised).
    Otherwise a label is derived from *name*:
      1. Drop text in parentheses.
      2. Drop a leading verb from the known list.
      3. Keep at most the first 3 words.
      4. If still over 22 characters, cut at the last word boundary within 22 chars.
    The result always has its first letter capitalised.
    """
    if label is not None:
        stripped = label.strip()
        # A role prefix ("Designers: Request") or a cut-off clause ("Account and Set")
        # makes a poor sign, so those labels are rebuilt from the name instead.
        if stripped and len(stripped) <= 22 and ":" not in stripped and " and " not in stripped:
            return stripped[0].upper() + stripped[1:]

    # Derive from name
    text = _PARENS.sub("", name).strip()
    text = _ROLE_PREFIX.sub("", text).strip()
    text = _LEADING_VERBS.sub("", text).strip()
    # Two tasks joined by "and": keep the first, unless it is only a generic word
    # ("Account and Set Up Two-Factor Authentication" -> "Two-Factor").
    if " and " in text:
        first, rest = text.split(" and ", 1)
        if len(first.split()) == 1 and first.lower() in _GENERIC_NOUNS:
            text = _LEADING_VERBS.sub("", rest.strip()).strip()
        else:
            text = first.strip()
    words = text.split()
    # Drop leftover joiners at the start ("and Set Up Laptop" -> "Laptop").
    while words and (words[0].lower() in _LEAD_FILLERS or " ".join(words[:2]).lower() == "set up"):
        words = words[2:] if " ".join(words[:2]).lower() == "set up" else words[1:]
    words = words[:3]
    # A sign never ends on a joining word ("GitHub Access and" -> "GitHub Access").
    while len(words) > 1 and words[-1].lower() in _TAIL_JOINERS:
        words = words[:-1]
    result = " ".join(words)
    if len(result) > 22:
        cut = result[:22].rsplit(" ", 1)[0]
        result = cut if cut else result[:22]
        parts = result.split()
        while len(parts) > 1 and parts[-1].lower() in _TAIL_JOINERS:
            parts = parts[:-1]
        result = " ".join(parts)
    if not result:
        result = name[:22]
    return result[0].upper() + result[1:]


def _make_id(topic_key: str, used: dict[str, int]) -> str:
    """Return a unique station id, appending ``_2``, ``_3`` … if needed."""
    base = topic_key
    if base not in used:
        used[base] = 1
        return base
    used[base] += 1
    return f"{base}_{used[base]}"


def _merge_roles(role_lists: list[list[str]]) -> list[str]:
    """Union of roles; ``["All"]`` wins if any member has it."""
    flat = [r for roles in role_lists for r in roles]
    if "All" in flat:
        return ["All"]
    seen: list[str] = []
    for r in flat:
        if r in _VALID_ROLES and r not in seen:
            seen.append(r)
    return seen or ["All"]


def _merge_tasks(task_lists: list[list[str]]) -> list[str]:
    """Union preserving order, dedup by exact case-insensitive match and by
    fuzzy similarity (token_set_ratio >= 85), capped at _MAX_TASKS."""
    kept_lower: list[str] = []  # lowercased versions of kept tasks
    result: list[str] = []
    for tasks in task_lists:
        for t in tasks:
            key = t.strip().lower()
            if not key:
                continue
            # Exact case-insensitive duplicate
            if key in kept_lower:
                continue
            # Fuzzy near-duplicate: drop if too similar to any already kept task
            if any(fuzz.token_set_ratio(key, k) >= 85 for k in kept_lower):
                continue
            kept_lower.append(key)
            result.append(t)
            if len(result) >= _MAX_TASKS:
                return result
    return result


def _dedup_sources(sources: list[dict]) -> list[dict]:
    """Deduplicate by (doc, page, quote), keeping first occurrence."""
    seen: set[tuple] = set()
    result: list[dict] = []
    for s in sources:
        key = (s["doc"], s["page"], s["quote"])
        if key not in seen:
            seen.add(key)
            result.append(s)
    return result


def _doc_name(source: dict) -> str:
    return source.get("doc", "")


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------


def build_stations_by_id(doc_results: list[dict]) -> dict[str, Any]:
    """Build the ``stations_by_id`` mapping, annotating each station with ``_doc``.

    The id scheme is ``d{doc_index}s{station_index}`` (same as consolidate.py).
    Each station dict is annotated in-place with a ``_doc`` key containing the
    document filename so that ``build_map`` can compute interchange lines and
    match scores correctly.
    """
    result: dict[str, Any] = {}
    for di, doc in enumerate(doc_results):
        filename = doc.get("filename", f"doc{di}.pdf")
        for si, station in enumerate(doc.get("stations", [])):
            sid = f"d{di}s{si}"
            annotated = dict(station)
            annotated["_doc"] = filename
            result[sid] = annotated
    return result


def build_map(
    groups: list[dict],
    stations_by_id: dict[str, Any],
    provider_info: Callable[[], dict[str, str]],
    page_texts_by_doc: dict[str, list[dict]] | None = None,
) -> tuple[dict, list[str], list[dict]]:
    """Build a MapData dict from consolidation groups.

    Parameters
    ----------
    groups:
        List of ConsolidatedGroup dicts (from consolidate.py).
    stations_by_id:
        ``{id: ExtractedStationResult}`` with ``_doc`` annotation.
        Build with :func:`build_stations_by_id`.
    provider_info:
        Callable returning ``{"provider": str, "model": str}``.
    page_texts_by_doc:
        Optional ``{filename: [{"page": int, "text": str}]}`` for recomputing
        match scores.  When omitted, match is set to null.

    Returns
    -------
    (map_data, dropped_names, absorbed)
        ``map_data`` is a MapData dict that passes ``assert_valid_map``.
        ``dropped_names`` is the list of station names that could not be
        absorbed because every kept station was already at 8 tasks.
        ``absorbed`` is a list of ``{"name": group name, "into": host id}``.

    Raises
    ------
    MapValidationError
        If the built map is invalid (programming error, should not happen).
    """
    if page_texts_by_doc is None:
        page_texts_by_doc = {}

    # --- Rank and trim to 20 ---
    ranked = _rank_groups(groups, stations_by_id)
    kept = ranked[:_MAX_STATIONS]
    overflow_groups = ranked[_MAX_STATIONS:]

    # --- Build stations ---
    used_ids: dict[str, int] = {}
    stations: list[dict] = []

    for group in kept:
        station = _build_station(group, stations_by_id, used_ids, page_texts_by_doc)
        stations.append(station)

    # --- Absorb overflow groups into kept stations ---
    dropped_names: list[str] = []
    absorbed: list[dict] = []

    for ov_group in overflow_groups:
        host_idx = _find_host(ov_group, stations, stations_by_id)
        if host_idx is None:
            dropped_names.append(ov_group["name"])
            continue
        _absorb_group(ov_group, stations[host_idx], stations_by_id)
        absorbed.append({"name": ov_group["name"], "into": stations[host_idx]["id"]})

    # --- Meta ---
    info = provider_info()
    meta = {
        "provider": info.get("provider", "ollama"),
        "model": info.get("model", ""),
        "generated_at": datetime.now(UTC).isoformat(),
        "sample": False,
    }

    map_data = {
        "version": 1,
        "title": "Northwind Labs onboarding",
        "lines": [
            {"id": "tools", "name": "Tools", "color": _LINE_COLORS["tools"]},
            {"id": "people", "name": "People", "color": _LINE_COLORS["people"]},
            {"id": "policies", "name": "Policies", "color": _LINE_COLORS["policies"]},
        ],
        "stations": stations,
        "meta": meta,
    }

    assert_valid_map(map_data)

    return map_data, dropped_names, absorbed


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _rank_groups(groups: list[dict], stations_by_id: dict[str, Any]) -> list[dict]:
    """Sort groups by priority (ascending key = higher priority):

    1. Groups whose members come from 2+ different documents first (0 = multi-doc).
    1b. Role-specific groups (roles other than "All") before groups for everyone.
    2. Groups with no member flagged needs_review before those that have one.
    3. More distinct tasks (negated, so more tasks = smaller value).
    4. Earlier minimum day.
    5. Name alphabetically.
    """

    def _key(g: dict) -> tuple:
        members = g.get("members", [])
        # (a) multi-doc: 0 if 2+ distinct _doc values, else 1
        docs = {stations_by_id[m].get("_doc") for m in members if m in stations_by_id}
        is_single_doc = 0 if len(docs) >= 2 else 1
        # (b) needs_review: 0 if none of the members need review, else 1
        has_review = any(
            stations_by_id[m].get("status") == "needs_review"
            for m in members
            if m in stations_by_id
        )
        needs_review_flag = 1 if has_review else 0
        # (c) distinct tasks (more is better → negate)
        task_count = sum(
            len(stations_by_id[m].get("tasks", [])) for m in members if m in stations_by_id
        )
        # (d) earliest day
        min_day = min(
            (stations_by_id[m].get("day", 14) for m in members if m in stations_by_id),
            default=14,
        )
        # (e) name
        # (a2) role-specific stations (not only "All") come next, so every role keeps its stops
        role_specific = any(
            "All" not in (stations_by_id[m].get("roles") or ["All"])
            for m in members
            if m in stations_by_id
        )
        role_flag = 0 if role_specific else 1
        return (
            is_single_doc,
            role_flag,
            needs_review_flag,
            -task_count,
            min_day,
            g.get("name", ""),
        )

    return sorted(groups, key=_key)


def _build_station(
    group: dict,
    stations_by_id: dict[str, Any],
    used_ids: dict[str, int],
    page_texts_by_doc: dict[str, list[dict]],
) -> dict:
    """Build one MapData Station from a group."""
    members = [stations_by_id[m] for m in group.get("members", []) if m in stations_by_id]
    group_line = group.get("line", "tools")
    if group_line not in _VALID_LINES:
        group_line = "tools"

    # --- lines (interchange detection) ---
    # Build ordered set starting with group line
    lines_set: list[str] = [group_line]
    # We need doc info per member; station dicts don't carry filename.
    # We reconstruct doc per member from the original id ("d{di}s{si}").
    # The _build_station_lines function stored doc info in stations_by_id via
    # the consolidate step, but those dicts are plain ExtractedStationResult —
    # they don't carry a filename.  We rely on the caller having annotated
    # each station with "_doc" before calling us (see _annotate_doc below).
    seen_docs: set[str] = set()
    for m_station in members:
        m_doc = m_station.get("_doc", "")
        m_line = m_station.get("line", "")
        if m_line in _VALID_LINES and m_line != group_line:
            # Only add if this member comes from a different doc than any
            # member already contributing group_line.  Simplification: we
            # add an extra line whenever a member from a different doc has a
            # different line.
            if m_doc and m_doc not in seen_docs:
                if m_line not in lines_set:
                    lines_set.append(m_line)
        seen_docs.add(m_doc)

    # --- sources ---
    raw_sources: list[dict] = []
    for m_station in members:
        m_doc = m_station.get("_doc", "unknown.pdf")
        page = m_station.get("page", 1)
        quote = m_station.get("quote", "")
        # Compute match score
        page_texts = page_texts_by_doc.get(m_doc, [])
        if page_texts and quote:
            match_result = quote_match(quote, page_texts, page)
            match_val: int | None = round(match_result["match"])
        else:
            match_val = None
        raw_sources.append({"doc": m_doc, "page": page, "quote": quote, "match": match_val})

    # Dedup, sort by doc name, cap at 4
    deduped = _dedup_sources(raw_sources)
    deduped.sort(key=_doc_name)
    sources = deduped[:_MAX_SOURCES]

    # --- scalar fields ---
    days = [m.get("day", 5) for m in members]
    day = min(days) if days else 5

    roles = _merge_roles([m.get("roles", ["All"]) for m in members])
    tasks = _merge_tasks([m.get("tasks", []) for m in members])
    if not tasks:
        tasks = [group.get("name", "Complete task")]

    # --- status ---
    review_reasons = [
        m.get("review_reason", "") or "" for m in members if m.get("status") == "needs_review"
    ]
    if review_reasons:
        status = "needs_review"
        review_reason: str | None = "; ".join(r for r in review_reasons if r) or "Needs review"
    else:
        status = "ok"
        review_reason = None

    station_id = _make_id(
        re.sub(r"[^a-z0-9_]", "_", group.get("topic_key", "task").lower()),
        used_ids,
    )

    # --- label ---
    # For merged groups, prefer the group's label; fall back to make_label from group name.
    # For single-member groups, prefer the member's label.
    if len(members) == 1:
        member_label = members[0].get("label")
    else:
        member_label = None
    group_label = group.get("label") or member_label
    label = make_label(group_label, group.get("name", "Task"))

    return {
        "id": station_id,
        "name": group.get("name", "Task")[:60],
        "label": label,
        "line": group_line,
        "lines": lines_set,
        "day": max(1, min(14, day)),
        "topic_key": re.sub(r"[^a-z0-9_]", "_", group.get("topic_key", "task").lower()),
        "roles": roles,
        "tasks": tasks,
        "sources": sources,
        "status": status,
        "review_reason": review_reason,
        "conflict": None,
    }


# ---------------------------------------------------------------------------
# Overflow absorption helpers
# ---------------------------------------------------------------------------


def _score_host(ov_group: dict, host: dict, ov_docs: set[str]) -> float:
    """Return a relatedness score between an overflow group and a kept station.

    score = +1.5 if same primary line
           + 2   if any host source doc is among the overflow group's member docs
           + number of shared significant words between
             (host name + topic_key) and (group name + topic_key)
           + token_set_ratio(host name, group name) / 50

    Parameters
    ----------
    ov_group:
        The overflow group dict (must have ``name``, ``line``, ``topic_key``).
    host:
        A kept station dict (must have ``name``, ``line``, ``topic_key``, ``sources``).
    ov_docs:
        Set of ``_doc`` values from the overflow group's members, pre-computed
        once per group by :func:`_find_host`.
    """
    score: float = 0.0
    if host.get("line") == ov_group.get("line"):
        score += 1.5
    if any(s.get("doc") in ov_docs for s in host.get("sources", [])):
        score += 2.0
    host_words = _significant_words(host.get("name", "") + " " + host.get("topic_key", ""))
    ov_words = _significant_words(ov_group.get("name", "") + " " + ov_group.get("topic_key", ""))
    score += len(host_words & ov_words)
    score += token_set_ratio(host.get("name", ""), ov_group.get("name", "")) / 50.0
    return score


def _group_day(ov_group: dict, stations_by_id: dict[str, Any]) -> int:
    """Return the minimum day of an overflow group's members."""
    members = ov_group.get("members", [])
    days = [stations_by_id[m].get("day", 14) for m in members if m in stations_by_id]
    return min(days) if days else 14


def _find_host(ov_group: dict, stations: list[dict], stations_by_id: dict[str, Any]) -> int | None:
    """Return the index of the best host station for *ov_group*, or None if all full."""
    best_idx: int | None = None
    best_score: float = -1.0
    best_day_diff: int = 999
    ov_day = _group_day(ov_group, stations_by_id)
    # Compute member docs once; passed to _score_host to detect shared documents.
    ov_docs: set[str] = {
        stations_by_id[m]["_doc"]
        for m in ov_group.get("members", [])
        if m in stations_by_id and stations_by_id[m].get("_doc")
    }

    for idx, station in enumerate(stations):
        if len(station.get("tasks", [])) >= _MAX_TASKS:
            continue  # host is full
        score = _score_host(ov_group, station, ov_docs)
        day_diff = abs(station.get("day", 5) - ov_day)
        if score > best_score or (score == best_score and day_diff < best_day_diff):
            best_score = score
            best_idx = idx
            best_day_diff = day_diff

    return best_idx


def _absorb_group(ov_group: dict, host: dict, stations_by_id: dict[str, Any]) -> None:
    """Merge an overflow group's tasks and sources into *host* in-place.

    Appends the group name as a task plus up to 2 of the group's own tasks
    (from members, after fuzzy dedup against existing host tasks), respecting
    the 8-task cap.  Appends the group's sources (dedup, up to 6-source cap).
    Updates status/review_reason if the group is needs_review.
    """
    ov_name = ov_group.get("name", "")
    members = [stations_by_id[m] for m in ov_group.get("members", []) if m in stations_by_id]

    # Collect member tasks
    member_tasks: list[str] = []
    for m in members:
        for t in m.get("tasks", []):
            if t not in member_tasks:
                member_tasks.append(t)

    # Collect member sources
    member_sources: list[dict] = []
    for m in members:
        m_doc = m.get("_doc", "unknown.pdf")
        page = m.get("page", 1)
        quote = m.get("quote", "")
        if quote:
            # Keep the score computed at extraction, so folded-in sources stay verified.
            member_sources.append(
                {"doc": m_doc, "page": page, "quote": quote, "match": m.get("match")}
            )

    # Build candidate tasks: group name first, then up to 2 member tasks.
    existing_tasks: list[str] = host.get("tasks", [])
    kept_lower = [t.strip().lower() for t in existing_tasks]
    result = list(existing_tasks)

    candidates = [ov_name] if ov_name else []
    own_added = 0
    name_key = ov_name.strip().lower()
    for t in member_tasks:
        if own_added >= 2:
            break
        key = t.strip().lower()
        # Skip if too similar to the group name itself
        if key == name_key or fuzz.token_set_ratio(key, name_key) >= 85:
            continue
        candidates.append(t)
        own_added += 1

    for t in candidates:
        if len(result) >= _MAX_TASKS:
            break
        key = t.strip().lower()
        if not key:
            continue
        if key in kept_lower:
            continue
        if any(fuzz.token_set_ratio(key, k) >= 85 for k in kept_lower):
            continue
        kept_lower.append(key)
        result.append(t)

    host["tasks"] = result

    # Absorb sources (dedup, cap at _MAX_SOURCES)
    combined = _dedup_sources(host.get("sources", []) + member_sources)
    host["sources"] = combined[:_MAX_SOURCES]

    # Propagate needs_review from any member
    review_reasons = [
        m.get("review_reason", "") or "" for m in members if m.get("status") == "needs_review"
    ]
    if review_reasons:
        reason = "; ".join(r for r in review_reasons if r) or "Needs review"
        if host.get("status") != "needs_review":
            host["status"] = "needs_review"
            host["review_reason"] = reason
        else:
            existing_reason = host.get("review_reason") or ""
            if reason not in existing_reason:
                host["review_reason"] = existing_reason + "; " + reason
