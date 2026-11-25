"""Build backend/data/sample_map.json from ground_truth.json and parsed page texts.

Usage:
    backend/.venv/bin/python backend/scripts/build_sample_map.py

This script is committed and re-runnable.  Its output (sample_map.json) is
committed as real data from our own documents.

Match scores are computed with quote_match, not typed in manually.
The 3 ground-truth conflicts are stored as status:"conflict" stations with
a/b sides, quotes copied from the parsed text, and resolution:null.
meta.provider is "sample", meta.model is "none", sample is True, and
generated_at is the real UTC time when the script runs.
The resulting file passes assert_valid_map.

Interchange rule
----------------
Each source document has a home line:
  IT_Setup_Guide.pdf    -> tools
  Security_Policy.pdf   -> policies
  Benefits_Overview.pdf -> policies
  Team_Directory.pdf    -> people
  Employee_Handbook.pdf -> the station's own line (no additional line)

A station's ``lines`` array starts with its own (ground-truth) line.  For
every source document whose home line differs from the station's own line,
that home line is added to ``lines`` (deduplicated, capped at 3).  This
produces interchange stations wherever a task is sourced from documents that
live on different lines — for example a station on the "tools" line that is
also sourced from "Security_Policy.pdf" (home: policies) will appear on both
the tools and policies rails.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup — make backend/ importable
# ---------------------------------------------------------------------------

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))

from pipeline.match import quote_match  # noqa: E402
from pipeline.merge import make_label  # noqa: E402
from pipeline.validate import assert_valid_map  # noqa: E402

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_GROUND_TRUTH = _BACKEND / "eval" / "ground_truth.json"
_PARSED_DIR = _BACKEND / "data" / "parsed"
_OUTPUT = _BACKEND / "data" / "sample_map.json"

_LINE_COLORS = {
    "tools": "#2457D6",
    "people": "#C2480A",
    "policies": "#0B7D6E",
}

# Map ground-truth line names (capitalised) to schema line ids (lowercase)
_LINE_ID = {
    "Tools": "tools",
    "People": "people",
    "Policies": "policies",
}

# Home line for each source document.
# Employee_Handbook.pdf uses the station's own line (no extra line added).
_DOC_HOME_LINE: dict[str, str | None] = {
    "IT_Setup_Guide.pdf": "tools",
    "Security_Policy.pdf": "policies",
    "Benefits_Overview.pdf": "policies",
    "Team_Directory.pdf": "people",
    "Employee_Handbook.pdf": None,  # inherits the station's own line — no extra line
}


# ---------------------------------------------------------------------------
# Load helpers
# ---------------------------------------------------------------------------


def _load_parsed(doc: str) -> list[dict]:
    stem = Path(doc).stem
    p = _PARSED_DIR / f"{stem}.json"
    if not p.exists():
        print(f"  WARNING: no parsed file for {doc}")
        return []
    data = json.loads(p.read_text())
    return data.get("page_texts", [])


def _build_lines(station_line: str, sources: list[dict]) -> list[str]:
    """Build the ``lines`` array for a station.

    Starts with *station_line*.  For each source doc whose home line is
    different from *station_line* (and not None / same), that home line is
    added.  The array is deduplicated and capped at 3.
    """
    lines: list[str] = [station_line]
    for src in sources:
        doc = src.get("doc", "")
        home = _DOC_HOME_LINE.get(doc)  # None means "same as station line"
        if home and home != station_line and home not in lines:
            lines.append(home)
        if len(lines) >= 3:
            break
    return lines


# ---------------------------------------------------------------------------
# Main build
# ---------------------------------------------------------------------------


def build() -> None:
    gt = json.loads(_GROUND_TRUTH.read_text())

    # Pre-load all page_texts indexed by doc name
    page_texts_by_doc: dict[str, list[dict]] = {}
    for station in gt["stations"]:
        for src in station["sources"]:
            doc = src["doc"]
            if doc not in page_texts_by_doc:
                page_texts_by_doc[doc] = _load_parsed(doc)

    conflict_keys = {c["topic_key"] for c in gt["conflicts"]}
    conflict_map = {c["topic_key"]: c for c in gt["conflicts"]}

    stations: list[dict] = []
    for gt_station in gt["stations"]:
        topic_key = gt_station["topic_key"]
        gt_line = gt_station.get("line", "tools")
        line_id = _LINE_ID.get(gt_line, gt_line.lower())

        # Build sources with real match scores
        sources: list[dict] = []
        for src in gt_station["sources"]:
            doc = src["doc"]
            page = src["page"]
            quote = src["quote"]
            page_texts = page_texts_by_doc.get(doc, [])
            if page_texts:
                mr = quote_match(quote, page_texts, page)
                match_val: int | None = mr["match"]
            else:
                match_val = None
            sources.append({"doc": doc, "page": page, "quote": quote, "match": match_val})

        # Determine status and conflict
        is_conflict = topic_key in conflict_keys
        if is_conflict:
            gt_conflict = conflict_map[topic_key]
            # Build conflict sides with quotes from sources
            a_doc = gt_conflict["a"]["doc"]
            a_page = gt_conflict["a"]["page"]
            b_doc = gt_conflict["b"]["doc"]
            b_page = gt_conflict["b"]["page"]

            # Find quotes from sources
            a_quote = next(
                (s["quote"] for s in sources if s["doc"] == a_doc and s["page"] == a_page),
                gt_conflict["a"].get("quote", ""),
            )
            b_quote = next(
                (s["quote"] for s in sources if s["doc"] == b_doc and s["page"] == b_page),
                gt_conflict["b"].get("quote", ""),
            )

            conflict_obj = {
                "summary": gt_conflict["summary"],
                "a": {"doc": a_doc, "page": a_page, "quote": a_quote},
                "b": {"doc": b_doc, "page": b_page, "quote": b_quote},
                "resolution": None,
            }
            status = "conflict"
            review_reason = None
        else:
            conflict_obj = None
            status = "ok"
            review_reason = None

        # Apply interchange rule: add home lines of source documents
        lines_set = _build_lines(line_id, sources)

        # Collect roles
        gt_roles = gt_station.get("roles", ["All"])

        # tasks: not in ground truth — build a minimal placeholder from name
        tasks = [f"Complete {gt_station['name']}"]

        station: dict = {
            "id": topic_key,
            "name": gt_station["name"],
            "label": make_label(None, gt_station["name"]),
            "line": line_id,
            "lines": lines_set,
            "day": gt_station.get("day", 5),
            "topic_key": topic_key,
            "roles": gt_roles,
            "tasks": tasks,
            "sources": sources,
            "status": status,
            "review_reason": review_reason,
            "conflict": conflict_obj,
        }
        stations.append(station)

    # Trim to 20 (should be fine — ground truth has 18)
    stations = stations[:20]

    map_data = {
        "version": 1,
        "title": "Northwind Labs onboarding",
        "lines": [
            {"id": "tools", "name": "Tools", "color": _LINE_COLORS["tools"]},
            {"id": "people", "name": "People", "color": _LINE_COLORS["people"]},
            {"id": "policies", "name": "Policies", "color": _LINE_COLORS["policies"]},
        ],
        "stations": stations,
        "meta": {
            "provider": "sample",
            "model": "none",
            "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sample": True,
        },
    }

    assert_valid_map(map_data)

    _OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    _OUTPUT.write_text(json.dumps(map_data, indent=2))
    print(f"Written {_OUTPUT}")

    # Report
    conflict_count = sum(1 for s in stations if s["status"] == "conflict")
    interchange_count = sum(1 for s in stations if len(s["lines"]) > 1)
    print(
        f"  Stations: {len(stations)}, conflicts: {conflict_count},"
        f" interchange: {interchange_count}"
    )


if __name__ == "__main__":
    build()
