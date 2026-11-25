"""Tests for sample_map.json validity and prompt safety.

1. sample_map.json passes assert_valid_map and has exactly 3 conflict stations.
2. The extraction prompt text does not contain any topic_key from ground_truth.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
_SAMPLE_MAP = _BACKEND / "data" / "sample_map.json"
_GROUND_TRUTH = _BACKEND / "eval" / "ground_truth.json"


# ---------------------------------------------------------------------------
# 1. sample_map.json passes assert_valid_map and has 3 conflicts
# ---------------------------------------------------------------------------


def test_sample_map_passes_validation() -> None:
    """sample_map.json is a valid MapData and contains exactly 3 conflict stations."""
    from pipeline.validate import assert_valid_map

    assert (
        _SAMPLE_MAP.exists()
    ), "backend/data/sample_map.json does not exist — run build_sample_map.py"
    data = json.loads(_SAMPLE_MAP.read_text())

    # Must pass schema + cross-field validation (raises MapValidationError on failure)
    assert_valid_map(data)

    conflict_stations = [s for s in data.get("stations", []) if s.get("status") == "conflict"]
    assert len(conflict_stations) == 3, (
        f"Expected 3 conflict stations, found {len(conflict_stations)}: "
        + str([s["id"] for s in conflict_stations])
    )


# ---------------------------------------------------------------------------
# 2. Extraction prompt does not contain ground-truth topic_keys
# ---------------------------------------------------------------------------


def test_prompt_does_not_contain_ground_truth_keys() -> None:
    """The extraction prompt must not contain any topic_key from ground_truth.json.

    If a ground-truth topic_key appears verbatim in the prompt, the model's
    output for those keys is not independent of the ground truth, which
    invalidates the evaluation.
    """
    from pipeline.extract import _build_prompt

    gt = json.loads(_GROUND_TRUTH.read_text())
    gt_keys = {s["topic_key"] for s in gt.get("stations", [])}

    # Build a sample prompt with placeholder text
    sample_prompt = _build_prompt("Document: test.pdf\n=== Page 1 ===\nSome content here.")

    for key in gt_keys:
        # Check the topic_key does not appear as a whole word in the prompt
        pattern = r"\b" + re.escape(key) + r"\b"
        assert not re.search(pattern, sample_prompt), (
            f"Ground-truth topic_key '{key}' found verbatim in extraction prompt. "
            "Remove it — examples in the prompt must not come from sample documents."
        )
