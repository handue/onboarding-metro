"""Conflict detection for onboarding map stations.

Public API
----------
extract_constraints(quote) -> list[tuple[float, str]]
find_candidates(station) -> list[tuple[source_a, source_b]]
detect_conflicts(map_data, generate_fn) -> tuple[dict, dict]
"""

from __future__ import annotations

import copy
import json
import logging
import re
import time

from pipeline.llm import ModelUnreachableError
from pipeline.llm import generate as _default_generate

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Number-word -> int
# ---------------------------------------------------------------------------

_WORD_TO_NUM: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_NUM_WORD = r"(?:" + "|".join(_WORD_TO_NUM) + r"|\d+(?:\.\d+)?)"


def _to_float(s: str) -> float:
    s = s.strip().lower()
    if s in _WORD_TO_NUM:
        return float(_WORD_TO_NUM[s])
    return float(s)


# ---------------------------------------------------------------------------
# extract_constraints
# ---------------------------------------------------------------------------

# Pattern order matters: more specific patterns first.
_PATTERNS: list[tuple[re.Pattern, str]] = [
    # "N business days"
    (re.compile(rf"\b({_NUM_WORD})\s+business\s+days?\b", re.I), "business_day"),
    # "N-hour" or "N hours"
    (re.compile(rf"\b({_NUM_WORD})[\s\-]hour(?:s)?\b", re.I), "hour"),
    # "within N hours"
    (re.compile(rf"\bwithin\s+({_NUM_WORD})\s+hours?\b", re.I), "hour"),
    # "first week" / "within their first week" / "end of week 1"
    (re.compile(r"\b(?:within\s+(?:their\s+)?)?first\s+week\b", re.I), "week_1"),
    (re.compile(r"\bend\s+of\s+week\s+1\b", re.I), "week_1"),
    # "N weeks"
    (re.compile(rf"\b({_NUM_WORD})\s+weeks?\b", re.I), "week"),
    # "end of Day N" / "by the end of Day N"
    (re.compile(rf"\bend\s+of\s+[Dd]ay\s+({_NUM_WORD})\b", re.I), "day"),
    # "within N days" / "N days"
    (re.compile(rf"\bwithin\s+({_NUM_WORD})\s+days?\b", re.I), "day"),
    (re.compile(rf"\b({_NUM_WORD})\s+days?\b", re.I), "day"),
    # "Day N" / "Day 1" standalone
    (re.compile(rf"\b[Dd]ay\s+({_NUM_WORD})\b", re.I), "day"),
]


def extract_constraints(quote: str) -> list[tuple[float, str]]:
    """Return a list of (amount, unit) time constraints found in *quote*."""
    results: list[tuple[float, str]] = []
    text = quote

    # We track spans already consumed so patterns don't double-count
    consumed: list[tuple[int, int]] = []

    def _overlaps(start: int, end: int) -> bool:
        return any(s < end and start < e for s, e in consumed)

    for pattern, unit in _PATTERNS:
        for m in pattern.finditer(text):
            start, end = m.start(), m.end()
            if _overlaps(start, end):
                continue
            consumed.append((start, end))
            if unit == "week_1":
                results.append((1.0, "week"))
            else:
                # group(1) holds the number; sentinel patterns with no group use 1
                try:
                    amount = _to_float(m.group(1))
                except IndexError:
                    amount = 1.0
                results.append((amount, unit))

    return results


# ---------------------------------------------------------------------------
# Normalise constraints to a comparable set (day-based)
# ---------------------------------------------------------------------------


def _normalise(constraints: list[tuple[float, str]]) -> set[float]:
    """Convert everything to fractional days for set-based comparison."""
    result: set[float] = set()
    for amount, unit in constraints:
        if unit == "hour":
            result.add(amount / 24.0)
        elif unit == "week":
            result.add(amount * 7.0)
        elif unit == "business_day":
            result.add(amount * 1.0)  # kept separate by multiplying by a prime sentinel
            # To distinguish business_day from plain day: encode as negative
            result.discard(amount * 1.0)
            result.add(-amount)  # use sign to separate unit kind
        else:  # "day"
            result.add(amount)
    return result


def _constraints_differ(a: list[tuple[float, str]], b: list[tuple[float, str]]) -> bool:
    """Return True if the two constraint lists differ when normalised."""
    return _normalise(a) != _normalise(b)


# ---------------------------------------------------------------------------
# find_candidates
# ---------------------------------------------------------------------------


def find_candidates(station: dict) -> list[tuple[dict, dict]]:
    """Return at most one (source_a, source_b) pair from different documents
    whose constraints are both non-empty and differ."""
    sources = station.get("sources", [])
    for i, src_a in enumerate(sources):
        ca = extract_constraints(src_a.get("quote", ""))
        if not ca:
            continue
        for src_b in sources[i + 1 :]:
            if src_b.get("doc") == src_a.get("doc"):
                continue
            cb = extract_constraints(src_b.get("quote", ""))
            if not cb:
                continue
            if _constraints_differ(ca, cb):
                return [(src_a, src_b)]
    return []


# ---------------------------------------------------------------------------
# detect_conflicts
# ---------------------------------------------------------------------------

_SYSTEM = "You check onboarding policies for contradictions. Reply with JSON only."

_JSON_SCHEMA = {"contradiction": "boolean", "summary": "string"}

_SCHEMA_FOR_GENERATE = {
    "type": "object",
    "properties": {
        "contradiction": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["contradiction", "summary"],
}


def _build_prompt(src_a: dict, src_b: dict) -> str:
    return (
        f'Document "{src_a["doc"]}", page {src_a.get("page", "?")}:\n'
        f'"{src_a["quote"]}"\n\n'
        f'Document "{src_b["doc"]}", page {src_b.get("page", "?")}:\n'
        f'"{src_b["quote"]}"\n\n'
        "Do these two passages give different requirements for the same thing? "
        "Answer with contradiction true or false and a one-sentence summary naming both values."
    )


def _parse_json(text: str) -> dict | None:
    """Try to extract a JSON object from *text*; return None on failure."""
    # First try the whole text
    try:
        return json.loads(text.strip())
    except (json.JSONDecodeError, ValueError):
        pass
    # Try to find the first {...} block
    m = re.search(r"\{[^{}]*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group())
        except (json.JSONDecodeError, ValueError):
            pass
    return None


def _fallback_summary(src_a: dict, src_b: dict) -> str:
    ca = extract_constraints(src_a.get("quote", ""))
    cb = extract_constraints(src_b.get("quote", ""))
    vals_a = ", ".join(f"{a} {u}" for a, u in ca) or "unknown"
    vals_b = ", ".join(f"{a} {u}" for a, u in cb) or "unknown"
    return f"Possible conflict: {vals_a} vs {vals_b} (not confirmed by the model)"


def detect_conflicts(
    map_data: dict,
    generate_fn=None,
) -> tuple[dict, dict]:
    """Detect conflicts in *map_data* using one model call per candidate pair.

    Returns (updated_map, stats).
    """
    if generate_fn is None:
        generate_fn = _default_generate

    result = copy.deepcopy(map_data)
    stations = result.get("stations", [])

    # Collect all candidates first so we can emit the count upfront
    candidate_map: list[tuple[int, dict, dict]] = []
    for idx, station in enumerate(stations):
        pairs = find_candidates(station)
        if pairs:
            src_a, src_b = pairs[0]
            candidate_map.append((idx, src_a, src_b))

    n_candidates = len(candidate_map)
    n_confirmed = 0
    n_unconfirmed = 0
    t0 = time.monotonic()

    unreachable = False

    for idx, src_a, src_b in candidate_map:
        station = stations[idx]

        if unreachable:
            # No more calls; mark as unconfirmed
            station["status"] = "conflict"
            station["conflict"] = {
                "summary": _fallback_summary(src_a, src_b),
                "a": {
                    "doc": src_a.get("doc"),
                    "page": src_a.get("page"),
                    "quote": src_a.get("quote"),
                },
                "b": {
                    "doc": src_b.get("doc"),
                    "page": src_b.get("page"),
                    "quote": src_b.get("quote"),
                },
                "resolution": None,
            }
            station["review_reason"] = None
            n_unconfirmed += 1
            continue

        prompt = _build_prompt(src_a, src_b)
        parsed = None

        for _attempt in range(2):
            try:
                raw = generate_fn(
                    prompt,
                    system=_SYSTEM,
                    json_schema=_SCHEMA_FOR_GENERATE,
                )
            except ModelUnreachableError:
                unreachable = True
                break
            parsed = _parse_json(raw)
            if parsed is not None:
                break

        if unreachable:
            station["status"] = "conflict"
            station["conflict"] = {
                "summary": _fallback_summary(src_a, src_b),
                "a": {
                    "doc": src_a.get("doc"),
                    "page": src_a.get("page"),
                    "quote": src_a.get("quote"),
                },
                "b": {
                    "doc": src_b.get("doc"),
                    "page": src_b.get("page"),
                    "quote": src_b.get("quote"),
                },
                "resolution": None,
            }
            station["review_reason"] = None
            n_unconfirmed += 1
            continue

        if parsed is None:
            # Unparseable after two attempts
            station["status"] = "conflict"
            station["conflict"] = {
                "summary": _fallback_summary(src_a, src_b),
                "a": {
                    "doc": src_a.get("doc"),
                    "page": src_a.get("page"),
                    "quote": src_a.get("quote"),
                },
                "b": {
                    "doc": src_b.get("doc"),
                    "page": src_b.get("page"),
                    "quote": src_b.get("quote"),
                },
                "resolution": None,
            }
            station["review_reason"] = None
            n_unconfirmed += 1
        elif parsed.get("contradiction"):
            station["status"] = "conflict"
            station["conflict"] = {
                "summary": parsed.get("summary", ""),
                "a": {
                    "doc": src_a.get("doc"),
                    "page": src_a.get("page"),
                    "quote": src_a.get("quote"),
                },
                "b": {
                    "doc": src_b.get("doc"),
                    "page": src_b.get("page"),
                    "quote": src_b.get("quote"),
                },
                "resolution": None,
            }
            station["review_reason"] = None
            n_confirmed += 1
        # else: contradiction false -> leave unchanged

    elapsed = round(time.monotonic() - t0, 3)
    stats = {
        "candidates": n_candidates,
        "confirmed": n_confirmed,
        "unconfirmed": n_unconfirmed,
        "seconds": elapsed,
    }
    return result, stats


# ---------------------------------------------------------------------------
# link_conflicting_groups
# ---------------------------------------------------------------------------

_STOP_WORDS = {
    "setup",
    "set",
    "the",
    "and",
    "your",
    "policy",
    "complete",
    "request",
    "understand",
    "follow",
    "rules",
    "with",
    "for",
    "from",
    "into",
    "enroll",
    "enrollment",
    "meeting",
    "meetings",
    "access",
    "account",
    "accounts",
    "training",
    "attend",
    "sign",
    "install",
    "required",
    "team",
    "new",
    "first",
    "day",
    "week",
    "connect",
    "onboarding",
    "all",
    "only",
    "engineers",
    "sales",
    "designers",
    "review",
}

_LINK_SYSTEM = "You compare onboarding requirements. Reply with JSON only."

_LINK_SCHEMA = {
    "type": "object",
    "properties": {
        "task_a": {"type": "string"},
        "task_b": {"type": "string"},
        "same_task": {"type": "boolean"},
        "contradiction": {"type": "boolean"},
        "summary": {"type": "string"},
    },
    "required": ["task_a", "task_b", "same_task", "contradiction", "summary"],
}


def _significant_words(text: str) -> set[str]:
    """Return meaningful words (3+ letters, not stop words) from *text*."""
    tokens = re.split(r"[\s_()]+", text.lower())
    return {t for t in tokens if len(t) >= 3 and t not in _STOP_WORDS}


def _group_docs(group: dict, stations_by_id: dict) -> set[str]:
    """Return the set of document names for all members of *group*."""
    docs: set[str] = set()
    for sid in group.get("members", []):
        st = stations_by_id.get(sid, {})
        doc = st.get("_doc")
        if doc:
            docs.add(doc)
    return docs


def _member_pair_matches(
    sta: dict,
    stb: dict,
) -> tuple[bool, float]:
    """Return (matches, score) for a cross-group member pair."""
    try:
        from rapidfuzz.fuzz import token_set_ratio  # type: ignore
    except ImportError:
        return False, 0.0

    quote_a = sta.get("quote", "")
    quote_b = stb.get("quote", "")
    ca = extract_constraints(quote_a)
    cb = extract_constraints(quote_b)
    if not ca or not cb:
        return False, 0.0
    if not _constraints_differ(ca, cb):
        return False, 0.0

    name_a = sta.get("name", "")
    name_b = stb.get("name", "")
    score = token_set_ratio(name_a, name_b)
    if score >= 85:
        return True, float(score)

    # Check shared significant words from name + topic_key
    words_a = _significant_words(name_a + " " + sta.get("topic_key", ""))
    words_b = _significant_words(name_b + " " + stb.get("topic_key", ""))
    if words_a & words_b:
        return True, float(score)

    return False, 0.0


def link_conflicting_groups(
    groups: list[dict],
    stations_by_id: dict,
    generate_fn=None,
    max_checks: int = 8,
) -> tuple[list[dict], dict]:
    """Link groups from different documents that describe the same requirement.

    Returns (new_groups, stats) without mutating the input *groups* list.
    """
    import copy as _copy

    if generate_fn is None:
        generate_fn = _default_generate

    t0 = time.monotonic()

    # Build candidates: list of (score, gi, gj, best_sta, best_stb)
    # where gi < gj are indices into groups, score is best token_set_ratio.
    candidates: list[tuple[float, int, int, dict, dict]] = []

    n = len(groups)
    for i in range(n):
        docs_i = _group_docs(groups[i], stations_by_id)
        for j in range(i + 1, n):
            docs_j = _group_docs(groups[j], stations_by_id)
            # Must be from different documents
            if docs_i & docs_j:
                continue
            best_score = -1.0
            best_sta: dict = {}
            best_stb: dict = {}
            for sid_a in groups[i].get("members", []):
                sta = stations_by_id.get(sid_a, {})
                for sid_b in groups[j].get("members", []):
                    stb = stations_by_id.get(sid_b, {})
                    matched, score = _member_pair_matches(sta, stb)
                    if matched and score > best_score:
                        best_score = score
                        best_sta = sta
                        best_stb = stb
            if best_score >= 0:
                candidates.append((best_score, i, j, best_sta, best_stb))

    # Sort by score descending
    candidates.sort(key=lambda x: x[0], reverse=True)

    n_candidates = len(candidates)
    n_checked = 0
    n_linked = 0
    n_skipped = 0

    # Work on a deep copy so we never mutate input
    new_groups = _copy.deepcopy(groups)
    # Track which original indices have been merged away
    merged_away: set[int] = set()

    if n_candidates > max_checks:
        n_skipped = n_candidates - max_checks
        logger.info(
            "link_conflicting_groups: skipping %d candidates (max_checks=%d)",
            n_skipped,
            max_checks,
        )

    for score, i, j, sta, stb in candidates[:max_checks]:
        if i in merged_away or j in merged_away:
            continue

        # Build prompt
        doc_a = sta.get("_doc", "?")
        doc_b = stb.get("_doc", "?")
        prompt = (
            f'Document "{doc_a}":\n"{sta.get("quote", "")}"\n\n'
            f'Document "{doc_b}":\n"{stb.get("quote", "")}"\n\n'
            "First name, in 2 to 4 words, the single task or rule each passage is about "
            "(task_a, task_b). Then answer same_task: true only if both passages are about "
            "that same task or rule, false if they are about different things. If same_task "
            "is true, set contradiction to true when they give different values "
            "(deadlines, notice, hours)."
        )

        parsed = None
        try:
            for _attempt in range(2):
                try:
                    raw = generate_fn(prompt, system=_LINK_SYSTEM, json_schema=_LINK_SCHEMA)
                except ModelUnreachableError:
                    elapsed = round(time.monotonic() - t0, 3)
                    return new_groups, {
                        "candidates": n_candidates,
                        "checked": n_checked,
                        "linked": n_linked,
                        "skipped": n_skipped,
                        "seconds": elapsed,
                    }
                parsed = _parse_json(raw)
                if parsed is not None:
                    break
        except Exception:
            parsed = None

        n_checked += 1

        if parsed and parsed.get("same_task"):
            # Merge j into i in the copied groups
            new_groups[i]["members"].extend(new_groups[j]["members"])
            merged_away.add(j)
            n_linked += 1

    # Rebuild groups list removing merged-away entries
    final_groups = [g for idx, g in enumerate(new_groups) if idx not in merged_away]

    elapsed = round(time.monotonic() - t0, 3)
    stats = {
        "candidates": n_candidates,
        "checked": n_checked,
        "linked": n_linked,
        "skipped": n_skipped,
        "seconds": elapsed,
    }
    return final_groups, stats


# ---------------------------------------------------------------------------
# merge_near_duplicates
# ---------------------------------------------------------------------------


def merge_near_duplicates(
    groups: list[dict],
    stations_by_id: dict,
) -> tuple[list[dict], int]:
    """Merge cross-document groups that are near-duplicates of each other.

    Two groups are near-duplicates if they share no document AND either:
    - Their combined significant words (all members' name + topic_key) share
      2 or more words, OR
    - token_set_ratio of the group names is >= 90.

    Merging is done repeatedly until no more merges are possible.
    Returns (new_groups, merge_count). Input is not mutated.
    """
    import copy as _copy

    try:
        from rapidfuzz.fuzz import token_set_ratio  # type: ignore
    except ImportError:
        return list(groups), 0

    working = _copy.deepcopy(groups)
    merge_count = 0

    def _group_docs_local(group: dict) -> set[str]:
        docs: set[str] = set()
        for sid in group.get("members", []):
            doc = stations_by_id.get(sid, {}).get("_doc")
            if doc:
                docs.add(doc)
        return docs

    def _group_sig_words(group: dict) -> set[str]:
        words: set[str] = set()
        for sid in group.get("members", []):
            st = stations_by_id.get(sid, {})
            words |= _significant_words(st.get("name", "") + " " + st.get("topic_key", ""))
        return words

    changed = True
    while changed:
        changed = False
        n = len(working)
        merged_away: set[int] = set()
        for i in range(n):
            if i in merged_away:
                continue
            docs_i = _group_docs_local(working[i])
            for j in range(i + 1, n):
                if j in merged_away:
                    continue
                docs_j = _group_docs_local(working[j])
                # Must be from different documents
                if docs_i & docs_j:
                    continue
                # Check name similarity
                name_score = token_set_ratio(working[i]["name"], working[j]["name"])
                if name_score >= 90:
                    working[i]["members"].extend(working[j]["members"])
                    merged_away.add(j)
                    merge_count += 1
                    changed = True
                    continue
                # Check shared significant words across all members
                words_i = _group_sig_words(working[i])
                words_j = _group_sig_words(working[j])
                if len(words_i & words_j) >= 2:
                    working[i]["members"].extend(working[j]["members"])
                    merged_away.add(j)
                    merge_count += 1
                    changed = True
        if merged_away:
            working = [g for idx, g in enumerate(working) if idx not in merged_away]

    return working, merge_count
