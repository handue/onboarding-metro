"""Run the real extract_document() on all 5 sample PDFs using the configured LLM.

Usage:
    backend/.venv/bin/python backend/scripts/extract_samples.py

Requirements:
    - Run backend/scripts/parse_samples.py first so the cache in
      backend/data/parsed/ is populated; this script uses that cache directly.
    - Set LLM_PROVIDER (default: ollama) and the matching credentials in .env.

For each document prints:
    - stations found, seconds, needs_review count, average match %, topic keys
    - how many ground-truth topic keys were produced exactly (informational)

Then prints a summary over all 5 documents.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure backend/ is on sys.path so pipeline imports work
# ---------------------------------------------------------------------------

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))

from pipeline.extract import extract_document  # noqa: E402
from pipeline.llm import ModelUnreachableError, provider_info  # noqa: E402
from pipeline.parse import _read_cache  # noqa: E402

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_EVAL = _BACKEND / "eval" / "ground_truth.json"


# ---------------------------------------------------------------------------
# Ground-truth helpers
# ---------------------------------------------------------------------------


def _load_gt_keys_by_doc() -> dict[str, set[str]]:
    """Return {doc_stem: set_of_topic_keys} from ground_truth.json."""
    gt = json.loads(_EVAL.read_text())
    result: dict[str, set[str]] = {}
    for station in gt["stations"]:
        for src in station.get("sources", []):
            stem = Path(src["doc"]).stem
            result.setdefault(stem, set()).add(station["topic_key"])
    return result


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    info = provider_info()
    gt_keys_by_doc = _load_gt_keys_by_doc()

    # Determine which parsed docs are available
    parsed_dir = _BACKEND / "data" / "parsed"
    stems = [p.stem for p in sorted(parsed_dir.glob("*.json"))]

    if not stems:
        print("No cached parsed documents found.")
        print("Run: backend/.venv/bin/python backend/scripts/parse_samples.py")
        sys.exit(1)

    print("=" * 72)
    print(f"extract_samples run  —  provider={info['provider']}  model={info['model']}")
    print("=" * 72)
    print(f"\nFound {len(stems)} cached document(s): {', '.join(s + '.pdf' for s in stems)}\n")

    total_stations = 0
    total_needs_review = 0
    total_match_sum = 0.0
    total_match_count = 0
    total_gt_exact = 0
    total_gt_possible = 0
    errors: list[str] = []

    for stem in stems:
        parsed_doc = _read_cache(stem)
        if parsed_doc is None:
            errors.append(f"{stem}.pdf: cache not found")
            continue

        # Make sure filename is set (may be missing in older caches)
        if not parsed_doc.get("filename"):
            parsed_doc["filename"] = stem + ".pdf"  # type: ignore[index]

        print(f"  → {parsed_doc['filename']} …", end="", flush=True)
        try:
            result = extract_document(parsed_doc)
        except ModelUnreachableError as exc:
            print(f" ERROR: {exc}")
            errors.append(f"{parsed_doc['filename']}: ModelUnreachableError: {exc}")
            continue
        except Exception as exc:
            print(f" ERROR: {exc}")
            errors.append(f"{parsed_doc['filename']}: {exc}")
            continue

        stations = result["stations"]
        n_stations = len(stations)
        n_review = sum(1 for s in stations if s["status"] == "needs_review")
        match_scores = [s["match"] for s in stations if s.get("match") is not None]
        avg_match = round(sum(match_scores) / len(match_scores), 1) if match_scores else 0.0
        topic_keys = [s["topic_key"] for s in stations]

        total_stations += n_stations
        total_needs_review += n_review
        total_match_sum += sum(match_scores)
        total_match_count += len(match_scores)

        # Ground-truth comparison (informational)
        gt_keys = gt_keys_by_doc.get(stem, set())
        produced_keys = set(topic_keys)
        exact_matches = len(gt_keys & produced_keys)
        total_gt_exact += exact_matches
        total_gt_possible += len(gt_keys)

        status_label = result["status"].upper()
        print(
            f" {status_label}  "
            f"stations={n_stations}  "
            f"needs_review={n_review}  "
            f"avg_match={avg_match}%  "
            f"{result['seconds']}s"
        )
        print(f"       topic_keys: {', '.join(topic_keys) or '(none)'}")
        if gt_keys:
            print(
                f"       GT match:   {exact_matches}/{len(gt_keys)} exact topic keys"
                f" (informational)"
            )

    total_avg_match = (
        round(total_match_sum / total_match_count, 1) if total_match_count > 0 else 0.0
    )

    print("\n" + "=" * 72)
    print(
        f"Summary: docs={len(stems)}  stations={total_stations}  "
        f"needs_review={total_needs_review}  "
        f"avg_match={total_avg_match}%"
    )
    print(f"GT key exact match: {total_gt_exact}/{total_gt_possible} " f"(informational only)")
    print("=" * 72)

    if errors:
        print("\nERRORS:")
        for err in errors:
            print(f"  {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
