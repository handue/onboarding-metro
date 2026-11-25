"""Accuracy evaluation of the AI-generated map against the ground truth."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from rapidfuzz import fuzz
except ImportError:  # pragma: no cover
    raise ImportError("rapidfuzz is required: pip install rapidfuzz")

_BACKEND = Path(__file__).parent.parent
_DEFAULT_MAP = _BACKEND / "data" / "extracted_map.json"
_GROUND_TRUTH = _BACKEND / "eval" / "ground_truth.json"
_OUT_DIR = _BACKEND / "eval"

# ---------------------------------------------------------------------------
# Text normalisation
# ---------------------------------------------------------------------------

_QUOTE_RE = re.compile(r"[\"'\u2018\u2019\u201c\u201d\u00ab\u00bb]")
_DASH_RE = re.compile(r"[\u2013\u2014\u2015\u2010\u2011]")
_WS_RE = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Lowercase, unify quotes/dashes, collapse whitespace."""
    text = text.lower()
    text = _QUOTE_RE.sub("'", text)
    text = _DASH_RE.sub("-", text)
    text = _WS_RE.sub(" ", text).strip()
    return text


# ---------------------------------------------------------------------------
# Station matching
# ---------------------------------------------------------------------------


def _best_match_score(ai_station: dict, gt_station: dict) -> float | None:
    """Return the best score for a candidate pair, or None if below threshold.

    A station carries the sources of smaller tasks folded into it, so a quote match
    alone does not mean the expected task is that station's own task. A quote match
    therefore also needs a related name (token_set_ratio >= 50), and the name
    similarity breaks ties between equal quote scores.
    """
    ai_sources = ai_station.get("sources") or []
    gt_sources = gt_station.get("sources") or []
    ai_name = normalise(str(ai_station.get("name") or ""))
    gt_name = normalise(str(gt_station.get("name") or ""))
    name_score = fuzz.token_set_ratio(ai_name, gt_name) if ai_name and gt_name else 0

    # 1. Quote match: same doc + partial_ratio >= 85, and a related name
    if name_score >= 50:
        for ai_src in ai_sources:
            for gt_src in gt_sources:
                if ai_src.get("doc") != gt_src.get("doc"):
                    continue
                ai_q = normalise(str(ai_src.get("quote") or ""))
                gt_q = normalise(str(gt_src.get("quote") or ""))
                if not ai_q or not gt_q:
                    continue
                score = fuzz.partial_ratio(ai_q, gt_q)
                if score >= 85:
                    return float(score) + name_score / 100

    # 2. Name match: token_set_ratio >= 80 (score penalised by -10)
    if name_score >= 80:
        return float(name_score - 10)

    return None


def _match_stations(ai_stations: list[dict], gt_stations: list[dict]) -> list[dict[str, Any]]:
    """Greedy one-to-one matching by best score (descending)."""
    # Collect all candidate pairs with scores
    candidates: list[tuple[float, int, int]] = []  # (score, ai_idx, gt_idx)
    for ai_idx, ai_st in enumerate(ai_stations):
        for gt_idx, gt_st in enumerate(gt_stations):
            score = _best_match_score(ai_st, gt_st)
            if score is not None:
                candidates.append((score, ai_idx, gt_idx))

    # Sort descending by score
    candidates.sort(key=lambda x: x[0], reverse=True)

    matched_ai: set[int] = set()
    matched_gt: set[int] = set()
    pairs: list[dict[str, Any]] = []

    for score, ai_idx, gt_idx in candidates:
        if ai_idx in matched_ai or gt_idx in matched_gt:
            continue
        matched_ai.add(ai_idx)
        matched_gt.add(gt_idx)
        pairs.append(
            {
                "gt": gt_stations[gt_idx].get("name", ""),
                "ai": ai_stations[ai_idx].get("name", ""),
                "score": round(score, 1),
            }
        )

    return pairs, matched_ai, matched_gt


# ---------------------------------------------------------------------------
# Core evaluation
# ---------------------------------------------------------------------------


def evaluate(map_data: dict, ground_truth: dict) -> dict:
    """Pure function: evaluate AI map against ground truth, return metrics dict."""
    ai_stations = map_data.get("stations") or []
    gt_stations = ground_truth.get("stations") or []
    gt_conflicts = ground_truth.get("conflicts") or []

    meta = map_data.get("meta") or {}

    # Station matching
    pairs, matched_ai_idxs, matched_gt_idxs = _match_stations(ai_stations, gt_stations)
    matched = len(pairs)

    ai_count = len(ai_stations)
    gt_count = len(gt_stations)

    precision = round(matched / ai_count, 3) if ai_count else 0.0
    recall = round(matched / gt_count, 3) if gt_count else 0.0

    # Build lookup: gt name -> ai station (for matched pairs)
    ai_idx_to_gt_idx: dict[int, int] = {}
    # Reconstruct from pairs list (re-match indices)
    _pair_names = {p["ai"] for p in pairs}

    # We need ai_idx -> gt_idx mapping for metrics; rebuild cleanly
    ai_name_to_idx = {st.get("name", ""): i for i, st in enumerate(ai_stations)}
    gt_name_to_idx = {st.get("name", ""): i for i, st in enumerate(gt_stations)}

    for p in pairs:
        ai_i = ai_name_to_idx.get(p["ai"])
        gt_i = gt_name_to_idx.get(p["gt"])
        if ai_i is not None and gt_i is not None:
            ai_idx_to_gt_idx[ai_i] = gt_i

    # Line accuracy over matched pairs
    line_correct = 0
    day_correct = 0
    for ai_i, gt_i in ai_idx_to_gt_idx.items():
        ai_st = ai_stations[ai_i]
        gt_st = gt_stations[gt_i]
        ai_line = (ai_st.get("line") or "").lower()
        gt_line = (gt_st.get("line") or "").lower()
        if ai_line == gt_line:
            line_correct += 1
        if ai_st.get("day") == gt_st.get("day"):
            day_correct += 1

    line_accuracy = round(line_correct / matched, 3) if matched else 0.0
    day_exact = round(day_correct / matched, 3) if matched else 0.0

    # Conflict metrics
    # GT conflict topic keys that were matched to an AI station with status == "conflict"
    gt_conflict_topic_keys = {c.get("topic_key") for c in gt_conflicts}
    # Build: gt topic_key -> gt station index
    gt_topic_key_to_idx: dict[str, int] = {
        st.get("topic_key", ""): i for i, st in enumerate(gt_stations)
    }

    caught = 0  # GT conflicts whose matched AI station has status == "conflict"
    for c in gt_conflicts:
        tk = c.get("topic_key", "")
        gt_i = gt_topic_key_to_idx.get(tk)
        if gt_i is None:
            continue
        # Find the AI station matched to this GT station
        ai_i = next((ai for ai, gt in ai_idx_to_gt_idx.items() if gt == gt_i), None)
        if ai_i is not None and ai_stations[ai_i].get("status") == "conflict":
            caught += 1

    conflicts_flagged = sum(1 for s in ai_stations if s.get("status") == "conflict")
    conflicts_correct = sum(
        1
        for ai_i, s in enumerate(ai_stations)
        if s.get("status") == "conflict"
        and ai_i in ai_idx_to_gt_idx
        and gt_stations[ai_idx_to_gt_idx[ai_i]].get("topic_key") in gt_conflict_topic_keys
    )

    n_gt_conflicts = len(gt_conflicts) if gt_conflicts else 1
    conflict_recall = round(caught / n_gt_conflicts, 3)
    conflict_precision = (
        round(conflicts_correct / conflicts_flagged, 3) if conflicts_flagged else None
    )

    # Sources
    sources_total = sum(len(s.get("sources") or []) for s in ai_stations)
    sources_verified = sum(
        1 for s in ai_stations for src in (s.get("sources") or []) if (src.get("match") or 0) >= 90
    )

    flagged_for_review = sum(1 for s in ai_stations if s.get("status") == "needs_review")

    # Missed / extra
    missed = [
        gt_stations[i].get("name", "") for i in range(len(gt_stations)) if i not in matched_gt_idxs
    ]
    extra = [
        ai_stations[i].get("name", "") for i in range(len(ai_stations)) if i not in matched_ai_idxs
    ]

    # Coverage: a GT station is covered if ANY AI source matches same doc + quote >= 85
    covered_gt_idxs: set[int] = set()
    for ai_st in ai_stations:
        for ai_src in ai_st.get("sources") or []:
            ai_doc = ai_src.get("doc")
            ai_q = normalise(str(ai_src.get("quote") or ""))
            if not ai_doc or not ai_q:
                continue
            for gt_i, gt_st in enumerate(gt_stations):
                if gt_i in covered_gt_idxs:
                    continue
                for gt_src in gt_st.get("sources") or []:
                    if gt_src.get("doc") != ai_doc:
                        continue
                    gt_q = normalise(str(gt_src.get("quote") or ""))
                    if not gt_q:
                        continue
                    if fuzz.partial_ratio(ai_q, gt_q) >= 85:
                        covered_gt_idxs.add(gt_i)
                        break

    covered = len(covered_gt_idxs)
    coverage = round(covered / gt_count, 3) if gt_count else 0.0
    uncovered = [
        gt_stations[i].get("name", "") for i in range(len(gt_stations)) if i not in covered_gt_idxs
    ]

    return {
        "provider": meta.get("provider", ""),
        "model": meta.get("model", ""),
        "map_generated_at": meta.get("generated_at", ""),
        "evaluated_at": datetime.now(UTC).isoformat(),
        "ai_stations": ai_count,
        "gt_stations": gt_count,
        "matched": matched,
        "precision": precision,
        "recall": recall,
        "line_accuracy": line_accuracy,
        "day_exact": day_exact,
        "conflicts_flagged": conflicts_flagged,
        "conflicts_correct": conflicts_correct,
        "conflict_recall": conflict_recall,
        "conflict_precision": conflict_precision,
        "sources_total": sources_total,
        "sources_verified": sources_verified,
        "flagged_for_review": flagged_for_review,
        "covered": covered,
        "coverage": coverage,
        "matched_pairs": pairs,
        "missed": missed,
        "extra": extra,
        "uncovered": uncovered,
    }


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------


def write_outputs(result: dict, out_dir: Path) -> None:
    """Write summary.json and REPORT.md into out_dir."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # summary.json — everything except the detail lists
    summary = {
        k: v
        for k, v in result.items()
        if k not in ("matched_pairs", "missed", "extra", "uncovered")
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    # REPORT.md
    lines: list[str] = []
    lines.append("# Evaluation Report\n")
    lines.append(f"**Model:** {result['model']}  ")
    lines.append(f"**Provider:** {result['provider']}  ")
    lines.append(f"**Map generated at:** {result['map_generated_at']}  ")
    lines.append(f"**Evaluated at:** {result['evaluated_at']}  ")
    lines.append("")

    lines.append("## Metrics\n")
    lines.append("| Metric | Value | Detail |")
    lines.append("|--------|-------|--------|")

    ai = result["ai_stations"]
    gt = result["gt_stations"]
    m = result["matched"]
    lines.append(f"| AI stations | {ai} | — |")
    lines.append(f"| GT stations | {gt} | — |")
    lines.append(f"| Matched | {m} | — |")
    lines.append(f"| Precision | {result['precision']} | {m}/{ai} |")
    lines.append(f"| Recall | {result['recall']} | {m}/{gt} |")
    lines.append(f"| Line accuracy | {result['line_accuracy']} | over {m} matched |")
    lines.append(f"| Day exact | {result['day_exact']} | over {m} matched |")
    lines.append(
        f"| Conflict recall | {result['conflict_recall']} | {result['conflicts_flagged']} flagged |"
    )
    lines.append(
        f"| Conflict precision | {result['conflict_precision']} "
        f"| {result['conflicts_correct']}/{result['conflicts_flagged']} |"
    )
    lines.append(
        f"| Sources verified (≥90) | {result['sources_verified']}/{result['sources_total']} | — |"
    )
    lines.append(f"| Flagged for review | {result['flagged_for_review']} | — |")
    cov = result["covered"]
    lines.append(
        f"| Coverage (task appears anywhere on the map) | {result['coverage']} | {cov}/{gt} |"
    )
    lines.append("")
    lines.append(
        "> Station match is one-to-one (each GT station is claimed by at most one AI station); "
        "coverage is many-to-one (a GT station is covered if any AI source—anywhere on the map—"
        "references the same document with a sufficiently similar quote)."
    )
    lines.append("")

    lines.append("## Matched\n")
    for p in result.get("matched_pairs") or []:
        lines.append(f"- GT: **{p['gt']}** ↔ AI: **{p['ai']}** (score={p['score']})")
    lines.append("")

    lines.append("## Missed (GT stations not matched)\n")
    for name in result.get("missed") or []:
        lines.append(f"- {name}")
    lines.append("")

    lines.append("## Extra (AI stations not matched)\n")
    for name in result.get("extra") or []:
        lines.append(f"- {name}")
    lines.append("")

    lines.append("## Uncovered (GT stations not covered by any AI source)\n")
    for name in result.get("uncovered") or []:
        lines.append(f"- {name}")
    lines.append("")

    (out_dir / "REPORT.md").write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _load_ground_truth() -> dict:
    return json.loads(_GROUND_TRUTH.read_text())


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate AI map against ground truth.")
    parser.add_argument(
        "--map",
        default=str(_DEFAULT_MAP),
        help="Path to extracted_map.json (default: backend/data/extracted_map.json)",
    )
    parser.add_argument(
        "--out-dir",
        default=str(_OUT_DIR),
        help="Directory to write summary.json and REPORT.md (default: backend/eval/)",
    )
    args = parser.parse_args(argv)

    map_path = Path(args.map)
    if not map_path.exists():
        print(f"ERROR: Map file not found: {map_path}", file=sys.stderr)
        sys.exit(1)

    map_data = json.loads(map_path.read_text())

    if map_data.get("meta", {}).get("sample"):
        print(
            "ERROR: Refusing to evaluate a sample map (meta.sample=true). "
            "Sample data is not real AI output.",
            file=sys.stderr,
        )
        sys.exit(1)

    gt = _load_ground_truth()
    result = evaluate(map_data, gt)
    write_outputs(result, Path(args.out_dir))

    summary = {k: v for k, v in result.items() if k not in ("matched_pairs", "missed", "extra")}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
