"""Validation for MapData and DocExtraction against JSON Schema files.

Schemas are the single source of truth; they live in backend/schemas/.
Extra cross-field rules that JSON Schema cannot express are checked here.

Public API
----------
validate_map(data) -> list[ValidationIssue]
validate_doc_extraction(data) -> list[ValidationIssue]
assert_valid_map(data) -> None   raises MapValidationError on failure
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema

# ---------------------------------------------------------------------------
# Schema loading — loaded once at import time from the schemas/ directory.
# ---------------------------------------------------------------------------

_SCHEMAS_DIR = Path(__file__).parent.parent / "schemas"


def _load(name: str) -> dict[str, Any]:
    return json.loads((_SCHEMAS_DIR / name).read_text())


_MAP_SCHEMA = _load("map.schema.json")
_DOC_EXTRACTION_SCHEMA = _load("doc_extraction.schema.json")


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class ValidationIssue:
    """A single schema or cross-field validation failure."""

    path: str
    """Dot/bracket path to the offending field, e.g. ``stations[3].day``."""
    message: str
    """Human-readable description of the problem."""
    station_index: int | None
    """Index of the failing station (0-based), or None if not station-scoped."""


class MapValidationError(ValueError):
    """Raised by :func:`assert_valid_map` when ``data`` is invalid."""

    def __init__(self, issues: list[ValidationIssue]) -> None:
        lines = [f"  {i.path}: {i.message}" for i in issues]
        super().__init__("Map validation failed:\n" + "\n".join(lines))
        self.issues = issues


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _jsonschema_issues(data: Any, schema: dict[str, Any]) -> list[ValidationIssue]:
    """Return one ValidationIssue per jsonschema validation error."""
    validator = jsonschema.Draft7Validator(schema)
    issues: list[ValidationIssue] = []
    for error in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        path_parts = list(error.absolute_path)
        path = _format_path(path_parts)
        # Determine station_index if the path starts with stations[N]
        station_index: int | None = None
        if len(path_parts) >= 2 and path_parts[0] == "stations":
            try:
                station_index = int(path_parts[1])
            except (TypeError, ValueError):
                pass
        issues.append(
            ValidationIssue(path=path, message=error.message, station_index=station_index)
        )
    return issues


def _format_path(parts: list[Any]) -> str:
    """Convert a list of path segments into a readable string like ``stations[2].day``."""
    if not parts:
        return "(root)"
    result = ""
    for part in parts:
        if isinstance(part, int):
            result += f"[{part}]"
        else:
            result = f"{result}.{part}" if result else str(part)
    return result


# ---------------------------------------------------------------------------
# Cross-field rules for MapData
# ---------------------------------------------------------------------------


def _cross_field_map_issues(data: Any) -> list[ValidationIssue]:
    """Check rules that JSON Schema alone cannot express."""
    if not isinstance(data, dict):
        return []

    issues: list[ValidationIssue] = []
    stations = data.get("stations", [])
    lines_list = data.get("lines", [])

    # Build the set of valid line ids from the map's lines array.
    valid_line_ids: set[str] = set()
    if isinstance(lines_list, list):
        for line in lines_list:
            if isinstance(line, dict) and isinstance(line.get("id"), str):
                valid_line_ids.add(line["id"])

    # Station id uniqueness
    seen_ids: dict[str, int] = {}
    if isinstance(stations, list):
        for idx, station in enumerate(stations):
            if not isinstance(station, dict):
                continue

            sid = station.get("id")
            if isinstance(sid, str):
                if sid in seen_ids:
                    issues.append(
                        ValidationIssue(
                            path=f"stations[{idx}].id",
                            message=(
                                f"Duplicate station id '{sid}'"
                                f" (first seen at stations[{seen_ids[sid]}])"
                            ),
                            station_index=idx,
                        )
                    )
                else:
                    seen_ids[sid] = idx

            # `line` must be in `lines`
            primary_line = station.get("line")
            station_lines = station.get("lines")
            if isinstance(primary_line, str) and isinstance(station_lines, list):
                if primary_line not in station_lines:
                    issues.append(
                        ValidationIssue(
                            path=f"stations[{idx}].line",
                            message=(
                                f"Primary line '{primary_line}' is not present in the station's"
                                f" 'lines' array {station_lines}"
                            ),
                            station_index=idx,
                        )
                    )

            # Every line id used by the station must exist in the map's lines array
            if isinstance(station_lines, list) and valid_line_ids:
                for line_id in station_lines:
                    if isinstance(line_id, str) and line_id not in valid_line_ids:
                        issues.append(
                            ValidationIssue(
                                path=f"stations[{idx}].lines",
                                message=(
                                    f"Line id '{line_id}' used by station is not defined"
                                    f" in the map's 'lines' array"
                                ),
                                station_index=idx,
                            )
                        )

            # status == "conflict" iff conflict is not null
            status = station.get("status")
            conflict = station.get("conflict")
            if isinstance(status, str):
                if status == "conflict" and conflict is None:
                    issues.append(
                        ValidationIssue(
                            path=f"stations[{idx}].conflict",
                            message="status is 'conflict' but 'conflict' field is null",
                            station_index=idx,
                        )
                    )
                elif status != "conflict" and conflict is not None:
                    issues.append(
                        ValidationIssue(
                            path=f"stations[{idx}].status",
                            message=(
                                f"status is '{status}' but 'conflict' field is non-null;"
                                " set status to 'conflict' or clear the conflict object"
                            ),
                            station_index=idx,
                        )
                    )

            # review_reason must be non-null when status is needs_review
            review_reason = station.get("review_reason")
            if status == "needs_review" and (review_reason is None or review_reason == ""):
                issues.append(
                    ValidationIssue(
                        path=f"stations[{idx}].review_reason",
                        message=(
                            "review_reason must be a non-empty string"
                            " when status is 'needs_review'"
                        ),
                        station_index=idx,
                    )
                )

    return issues


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------


def validate_map(data: Any) -> list[ValidationIssue]:
    """Validate *data* against the map schema plus cross-field rules.

    Returns a (possibly empty) list of :class:`ValidationIssue` objects.
    An empty list means the data is valid.
    """
    issues = _jsonschema_issues(data, _MAP_SCHEMA)
    issues += _cross_field_map_issues(data)
    return issues


def validate_doc_extraction(data: Any) -> list[ValidationIssue]:
    """Validate *data* against the doc_extraction schema.

    Returns a (possibly empty) list of :class:`ValidationIssue` objects.
    An empty list means the data is valid.
    """
    return _jsonschema_issues(data, _DOC_EXTRACTION_SCHEMA)


def assert_valid_map(data: Any) -> None:
    """Validate *data* and raise :class:`MapValidationError` if invalid.

    Raises
    ------
    MapValidationError
        Contains all discovered issues with their paths and messages.
    """
    issues = validate_map(data)
    if issues:
        raise MapValidationError(issues)
