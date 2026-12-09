"""Aggregate new-hire progress and summarize stuck points with Granite."""

from __future__ import annotations

import json
import re

from pipeline.llm import ModelUnreachableError
from pipeline.llm import generate as _default_generate

# Map station line names to default owners when station has no explicit owner.
_LINE_OWNER: dict[str, str] = {
    "tools": "IT",
    "people": "Manager",
    "policies": "HR",
}


def _owner_for(station: dict) -> str:
    """Return the owner: explicit station owner, then line-based fallback."""
    if station.get("owner"):
        return station["owner"]
    line = (station.get("line") or "").lower()
    return _LINE_OWNER.get(line, "HR")


def aggregate(map_data: dict, records: list[dict]) -> dict:
    """Aggregate progress records against the published map.

    Returns:
        {
            "hires": int,
            "stuck": list of up to 5 stuck stations (late > 0), sorted by late desc then day asc,
            "owners": dict owner -> total late count (only owners with > 0),
        }
    """
    hires = len(records)
    stations = map_data.get("stations", [])

    # Build sets of late/done station ids per record for O(1) lookup.
    late_sets = [set(r.get("late", [])) for r in records]
    done_sets = [set(r.get("done", [])) for r in records]

    stuck_stations = []
    owner_late: dict[str, int] = {}

    for station in stations:
        sid = station.get("id", "")
        late_count = sum(1 for ls in late_sets if sid in ls)
        done_count = sum(1 for ds in done_sets if sid in ds)
        owner = _owner_for(station)

        if late_count > 0:
            owner_late[owner] = owner_late.get(owner, 0) + late_count
            sources = station.get("sources") or []
            first_source = sources[0] if sources else {}
            stuck_stations.append(
                {
                    "id": sid,
                    "name": station.get("name", ""),
                    "owner": owner,
                    "day": station.get("day", 0),
                    "late": late_count,
                    "done": done_count,
                    "quote": first_source.get("quote", ""),
                    "doc": first_source.get("doc", ""),
                    "page": first_source.get("page", None),
                }
            )

    # Sort by late desc, then day asc; take top 5.
    stuck_stations.sort(key=lambda s: (-s["late"], s["day"]))
    stuck_stations = stuck_stations[:5]

    return {
        "hires": hires,
        "stuck": stuck_stations,
        "owners": owner_late,
    }


def allowed_numbers(agg: dict) -> set[int]:
    """Return the set of integers that may legitimately appear in a summary."""
    stuck = agg.get("stuck", [])
    hires = agg.get("hires", 0)
    allowed: set[int] = {hires, 1, 2, 3}
    for s in stuck:
        allowed.add(s["late"])
        allowed.add(s["done"])
        allowed.add(s["day"])
        # Numbers in the source text (e.g. "within 24 hours") may be quoted in the fix.
        allowed.update(int(n) for n in re.findall(r"\b\d+\b", s.get("quote") or ""))
        if s["page"] is not None:
            try:
                allowed.add(int(s["page"]))
            except (TypeError, ValueError):
                pass
    return allowed


def summarize(agg: dict, generate_fn=None) -> tuple[str | None, str]:
    """Call the LLM to summarize stuck points.

    Returns (summary_text | None, note).
    """
    if generate_fn is None:
        generate_fn = _default_generate

    stuck = agg.get("stuck", [])
    if not stuck:
        return (None, "No new hire is behind.")

    hires = agg["hires"]

    lines = []
    for s in stuck:
        lines.append(
            f"- {s['name']} (Day {s['day']}, owner {s['owner']}): "
            f"late for {s['late']} of {hires} new hires. "
            f'Source: "{s["quote"]}" ({s["doc"]}, page {s["page"]})'
        )
    steps_text = "\n".join(lines)

    prompt = (
        f"There are {hires} new hires currently onboarding.\n\n"
        f"Steps where new hires are behind:\n{steps_text}\n\n"
        'Reply with JSON {"summary": "..."}: at most 3 short sentences, under 50 words. '
        "Name only the one or two steps where the most new hires are behind, who should follow up, "
        "and one concrete fix grounded in the source text."
    )
    system = "You write short, factual notes for an HR team. Use only the numbers given."
    schema = {
        "type": "object",
        "properties": {"summary": {"type": "string"}},
        "required": ["summary"],
    }

    allowed = allowed_numbers(agg)

    def _try_once() -> str | None:
        try:
            raw = generate_fn(prompt, system=system, json_schema=schema)
        except ModelUnreachableError:
            raise
        try:
            parsed = json.loads(raw)
            text = parsed["summary"]
        except (json.JSONDecodeError, KeyError, TypeError):
            return None
        # Grounding check: every integer in the summary must be in allowed.
        nums = {int(m) for m in re.findall(r"\b\d+\b", text)}
        if not nums.issubset(allowed):
            return None
        return text

    try:
        result = _try_once()
        if result is None:
            result = _try_once()
    except ModelUnreachableError:
        return (None, "The model could not be reached.")

    if result is None:
        return (None, "The model's summary used numbers not in the data, so it was not shown.")

    return (result.strip(), "Written by IBM Granite from the numbers above.")
