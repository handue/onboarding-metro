"""Consolidation step: group per-document stations into unified groups.

After per-document extraction, one additional model call groups stations that
describe the same task or rule — even when they were assigned different
topic_keys by different documents.

The model is asked only for MERGES: groups with 2 or more members.  Every id
not mentioned in a returned merge stays its own singleton station.  This keeps
the response short and dramatically reduces the chance of hallucinated ids.

Small model mistakes are repaired silently instead of triggering a retry:
  - An id that appears in more than one group is kept in the first group only.
  - Unknown ids are ignored.
  - Groups left with fewer than 2 members after repair are dissolved.
  - The number of repairs is returned in the consolidate_done event.
Retry (and eventual fallback) only happen when the answer is not parseable
JSON or not the expected shape.

Public API
----------
consolidate(doc_results, generate_fn) -> (list[ConsolidatedGroup], bool, int)
    Takes all DocExtractionResult objects and returns
      (groups, fallback_used, repair_count).
    Each group covers one logical onboarding task across all documents.

ConsolidatedGroup shape
-----------------------
{
    "topic_key": str,
    "name": str,
    "line": "tools" | "people" | "policies",
    "members": [str, ...]  # ids like "d0s1"
}

Raises
------
ModelUnreachableError
    Propagated unchanged from generate_fn.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from pipeline.conflicts import _significant_words

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

ConsolidatedGroup = dict  # {"topic_key": str, "name": str, "line": str, "members": list[str]}

# The model only needs to return multi-member merges.
_MERGE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "merges": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "topic_key": {"type": "string"},
                    "name": {"type": "string"},
                    "line": {"type": "string", "enum": ["tools", "people", "policies"]},
                    "members": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["topic_key", "name", "line", "members"],
            },
        }
    },
    "required": ["merges"],
}

_CONSOLIDATION_SYSTEM = (
    "You are a JSON API. Identify which onboarding stations from multiple documents"
    " should be merged. Reply with JSON only."
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_station_id(doc_index: int, station_index: int) -> str:
    return f"d{doc_index}s{station_index}"


def _build_station_lines(doc_results: list[dict]) -> tuple[list[str], dict[str, Any]]:
    """Build the compact input lines for the model and an id->station lookup."""
    lines: list[str] = []
    by_id: dict[str, Any] = {}
    for di, doc in enumerate(doc_results):
        filename = doc.get("filename", f"doc{di}")
        for si, station in enumerate(doc.get("stations", [])):
            sid = _make_station_id(di, si)
            quote = station.get("quote", "")[:120]
            line_str = (
                f"{sid} | {filename} | {station.get('line', '')} | "
                f"{station.get('topic_key', '')} | {station.get('name', '')} | {quote}"
            )
            lines.append(line_str)
            by_id[sid] = station
    return lines, by_id


def _build_consolidation_prompt(station_lines: list[str]) -> str:
    body = "\n".join(station_lines)
    return f"""\
Below is a compact list of onboarding stations extracted from multiple documents.
Each line: id | doc | line | topic_key | name | first 120 chars of quote

{body}

Return ONLY the groups that should be MERGED (2 or more ids).
Do NOT list singleton stations — any id you omit stays its own station.

Merge when stations describe:
- The same task appearing in two or more documents (even if worded differently)
- Leftover sub-steps of one task in a single document
- Near-duplicates within one document (e.g. two "meet your manager" items)

NEVER merge stations that are different tasks just because they share a day or a line.

Each merged group must have a topic_key (lowercase words joined by _),
an imperative name (at most 60 chars), and a line (tools | people | policies).

Return JSON: {{"merges": [{{"topic_key": str, "name": str,
"line": "tools|people|policies", "members": [id, id, ...]}}]}}
An empty list is valid if nothing should be merged: {{"merges": []}}"""


def _parse_merges(text: str) -> dict | None:
    """Extract the first JSON object from model output."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i, ch in enumerate(text[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    return None
    return None


def _is_valid_shape(parsed: dict | None) -> str | None:
    """Return an error string if the parsed object is not the expected shape.

    Only checks for JSON-parse failure and missing/wrong-type 'merges' key.
    Individual member problems are handled by repair logic.
    """
    if parsed is None:
        return "Response was not valid JSON."
    merges = parsed.get("merges")
    if not isinstance(merges, list):
        return "Missing or non-array 'merges' key."
    return None


def _repair_merges(
    raw_merges: list[dict],
    all_ids: set[str],
) -> tuple[list[dict], int]:
    """Repair the raw merge list; return (repaired_merges, repair_count).

    Repairs applied (each one is counted and logged):
    1. An id in multiple groups → kept only in the first group.
    2. Unknown ids → removed.
    3. Groups with fewer than 2 members after repair → dissolved.
    """
    seen: set[str] = set()
    repairs = 0
    cleaned: list[dict] = []

    for g in raw_merges:
        members_in = g.get("members", [])
        members_out: list[str] = []
        for mid in members_in:
            if mid not in all_ids:
                logger.warning("Consolidation repair: unknown id '%s' — ignored", mid)
                repairs += 1
                continue
            if mid in seen:
                logger.warning(
                    "Consolidation repair: id '%s' in multiple groups — kept in first", mid
                )
                repairs += 1
                continue
            seen.add(mid)
            members_out.append(mid)

        if len(members_out) < 2:
            if members_out:
                # Only 1 member left after repair — dissolve; it stays singleton
                logger.warning(
                    "Consolidation repair: group '%s' has only 1 member after repair — dissolved",
                    g.get("topic_key", "?"),
                )
                repairs += 1
            # 0 members: silently skip
            continue

        cleaned.append(
            {
                "topic_key": g.get("topic_key", "task"),
                "name": g.get("name", "Task"),
                "line": g.get("line", "tools"),
                "members": members_out,
            }
        )

    return cleaned, repairs


def _build_groups(
    merges: list[dict],
    all_ids: set[str],
    by_id: dict[str, Any],
) -> list[ConsolidatedGroup]:
    """Build the full list of groups: merged groups + singletons for the rest."""
    # Collect which ids are covered by a merge
    covered: set[str] = set()
    for g in merges:
        covered.update(g["members"])

    # Singletons: every id not in a merge becomes its own group
    result: list[ConsolidatedGroup] = list(merges)
    for sid in all_ids:
        if sid in covered:
            continue
        station = by_id[sid]
        result.append(
            {
                "topic_key": station.get("topic_key", "task"),
                "name": station.get("name", "Task"),
                "line": station.get("line", "tools"),
                "members": [sid],
            }
        )
    return result


def _fallback_by_exact_key(
    by_id: dict[str, Any],
) -> list[ConsolidatedGroup]:
    """Group stations by exact topic_key as a fallback."""
    logger.warning("Consolidation: falling back to exact topic_key grouping")
    groups_by_key: dict[str, list[str]] = {}
    for sid, station in by_id.items():
        key = station.get("topic_key", "unknown")
        groups_by_key.setdefault(key, []).append(sid)

    result: list[ConsolidatedGroup] = []
    for key, members in groups_by_key.items():
        first = by_id[members[0]]
        result.append(
            {
                "topic_key": key,
                "name": first.get("name", key),
                "line": first.get("line", "tools"),
                "members": members,
            }
        )
    return result


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def consolidate(
    doc_results: list[dict],
    generate_fn: Callable[..., str] | None = None,
) -> tuple[list[ConsolidatedGroup], bool, int]:
    """Group stations across documents into logical onboarding tasks.

    Parameters
    ----------
    doc_results:
        List of DocExtractionResult dicts (only "ok" documents).
    generate_fn:
        Callable matching the signature of ``pipeline.llm.generate``.
        Defaults to the real ``generate``.  Pass a mock in tests.

    Returns
    -------
    (groups, fallback_used, repairs)
        groups: list of ConsolidatedGroup dicts (merges + singletons)
        fallback_used: True if exact-key fallback was used
        repairs: number of small model-answer repairs applied

    Raises
    ------
    ModelUnreachableError
        Propagated from generate_fn.
    """
    if generate_fn is None:
        from pipeline.llm import generate as _gen  # noqa: PLC0415

        generate_fn = _gen

    station_lines, by_id = _build_station_lines(doc_results)
    all_ids = set(by_id.keys())

    if not all_ids:
        return [], False, 0

    # Determine whether to use Ollama structured output
    try:
        from pipeline.llm import _provider  # noqa: PLC0415

        use_schema = _provider() == "ollama"
    except Exception:
        use_schema = False

    prompt = _build_consolidation_prompt(station_lines)
    raw = generate_fn(
        prompt,
        system=_CONSOLIDATION_SYSTEM,
        json_schema=_MERGE_SCHEMA if use_schema else None,
    )
    parsed = _parse_merges(raw)
    shape_error = _is_valid_shape(parsed)

    if shape_error:
        # Retry once with the error message
        retry_prompt = (
            prompt + f"\n\nPrevious attempt failed: {shape_error}\nPlease fix and try again."
        )
        raw = generate_fn(
            retry_prompt,
            system=_CONSOLIDATION_SYSTEM,
            json_schema=_MERGE_SCHEMA if use_schema else None,
        )
        parsed = _parse_merges(raw)
        shape_error = _is_valid_shape(parsed)

    if shape_error:
        logger.warning(
            "Consolidation: model gave invalid answer after retry (%s); using fallback",
            shape_error,
        )
        return _fallback_by_exact_key(by_id), True, 0

    assert parsed is not None
    raw_merges: list[dict] = parsed["merges"]

    # Repair small model mistakes
    repaired_merges, repairs = _repair_merges(raw_merges, all_ids)

    # Member guard: remove members that don't share a significant word with the
    # group name/topic_key and have token_set_ratio < 70. Each removal is a repair.
    try:
        from rapidfuzz.fuzz import token_set_ratio as _tsr  # noqa: PLC0415
    except ImportError:
        _tsr = None

    guarded_merges: list[dict] = []
    extra_singletons: list[dict] = []
    for g in repaired_merges:
        group_words = _significant_words(g["name"] + " " + g["topic_key"])
        kept: list[str] = []
        for mid in g["members"]:
            station = by_id[mid]
            member_words = _significant_words(
                station.get("name", "") + " " + station.get("topic_key", "")
            )
            shared = group_words & member_words
            ratio = _tsr(station.get("name", ""), g["name"]) if _tsr else 0
            if shared or ratio >= 70:
                kept.append(mid)
            else:
                logger.warning(
                    "Consolidation member guard: '%s' removed from group '%s'",
                    station.get("name", mid),
                    g["name"],
                )
                repairs += 1
                extra_singletons.append(mid)
        if len(kept) >= 2:
            guarded_merges.append({**g, "members": kept})
        elif len(kept) == 1:
            # Dissolve — the single remaining member becomes a singleton
            logger.warning(
                "Consolidation member guard: group '%s' dissolved to singleton after guard",
                g["name"],
            )
            repairs += 1
            extra_singletons.append(kept[0])
        # 0 kept: skip entirely

    # Build final group list (merges + singletons)
    groups = _build_groups(guarded_merges, all_ids, by_id)
    # extra_singletons are already in all_ids so _build_groups will have added them
    return groups, False, repairs
