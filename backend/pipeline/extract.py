"""Per-document extraction pipeline.

Public API
----------
extract_document(parsed_doc) -> DocExtractionResult
    Call the LLM to extract onboarding stations from a single parsed document.
    Validates, repairs, and annotates each station with quote-match scores.
    Saves the result to backend/data/extractions/<stem>.json.

DocExtractionResult shape
-------------------------
{
    "filename": str,
    "status": "ok" | "unusable",
    "stations": [ExtractedStationResult, ...],
    "raw_model_text": str,
    "seconds": float,
}

ExtractedStationResult shape
-----------------------------
{
    # all fields from the model (name, line, day, topic_key, roles, tasks, quote, page)
    "status": "ok" | "needs_review",
    "review_reason": str | None,
    "match": int,          # 0-100 from quote_match
}

Raises
------
ModelUnreachableError
    Passed up unchanged so the caller can distinguish infrastructure failures
    from bad model answers.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, TypedDict

from pipeline.llm import generate
from pipeline.match import quote_match
from pipeline.validate import validate_doc_extraction

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_BACKEND = Path(__file__).parent.parent
_EXTRACTIONS_DIR = _BACKEND / "data" / "extractions"

# ---------------------------------------------------------------------------
# Extraction result types
# ---------------------------------------------------------------------------


class ExtractedStationResult(TypedDict, total=False):
    name: str
    label: str
    line: str
    day: int
    topic_key: str
    roles: list[str]
    tasks: list[str]
    quote: str
    page: int
    status: str  # "ok" | "needs_review"
    review_reason: str | None
    match: int


class DocExtractionResult(TypedDict):
    filename: str
    status: str  # "ok" | "unusable"
    stations: list[ExtractedStationResult]
    raw_model_text: str
    seconds: float
    skipped_after_day_14: int


# ---------------------------------------------------------------------------
# Prompt construction
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = (
    "You turn company onboarding documents into a checklist for a new hire's first two weeks."
    " Reply with JSON only."
)

_EXTRACTION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "stations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "line": {"type": "string", "enum": ["tools", "people", "policies"]},
                    "day": {"type": "integer"},
                    "topic_key": {"type": "string"},
                    "roles": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["All", "Engineer", "Sales", "Designer"],
                        },
                    },
                    "tasks": {"type": "array", "items": {"type": "string"}},
                    "quote": {"type": "string"},
                    "page": {"type": "integer"},
                },
                "required": [
                    "name",
                    "line",
                    "day",
                    "topic_key",
                    "roles",
                    "tasks",
                    "quote",
                    "page",
                ],
            },
        }
    },
    "required": ["stations"],
}


def _build_doc_text(page_texts: list[dict], filename: str = "") -> str:
    """Build the document text with page markers for the prompt."""
    parts: list[str] = []
    for pt in page_texts:
        pg = pt.get("page", "?")
        text = pt.get("text", "").strip()
        if text:
            parts.append(f"=== Page {pg} ===\n{text}")
    text_body = "\n\n".join(parts)
    name_line = filename if filename else "unknown.pdf"
    return f"Document: {name_line}\n{text_body}"


# Prompt sections kept as module-level constants so no source line exceeds 100 chars.
_PROMPT_INTRO = (
    "Read the document and list the onboarding stations a NEW HIRE must act on"
    " or know during the FIRST 14 DAYS."
)
_PROMPT_WHAT_COUNTS = (
    "What counts as a station:\n"
    "- One thing the new hire must do (set up an account, meet someone, complete a training,"
    " enroll, sign a form), or one rule the new hire must follow that has a deadline or notice"
    " period (for example how many days of notice to give before planned leave, or how fast to"
    " return equipment). Enrolling in several benefit plans is ONE station.\n"
    '- Merge sub-steps of the same task into ONE station and list the sub-steps in "tasks"'
    ' (at most 5). Example: "download the app", "scan the QR code", "enter the code"'
    " are one station with three tasks.\n"
    "- Skip general background, perks with no action, contact lists, and anything that happens"
    " after day 14 (for example a 90-day review).\n"
    "- A typical 4-page document has 2 to 8 stations."
)
_PROMPT_FIELDS = (
    "Fields:\n"
    '- "name": short imperative name, at most 60 characters, for example "Set up VPN".\n'
    '- "line": "tools" for accounts, devices, software and security setup'
    ' (2FA, password manager, VPN, licenses); "people" for meeting or talking to people'
    ' (manager, buddy, team, HR session); "policies" for rules, training, acknowledgments,'
    " benefits enrollment, leave rules, equipment return."
    " Choose the line from what the new hire actually does, not from the heading or section"
    " the task appears under."
    ' Requesting a seat, license or account for any tool is "tools",'
    " even when only one role needs it."
    ' Job shadowing, a walkthrough with a person, or a meeting is "people".'
    ' "policies" only for rules to follow, trainings, acknowledgments, enrollment'
    " and leave or return rules.\n"
    '- "day": the day by which it must be done.'
    ' "Day N" -> N. "first week" or "end of week 1" -> 5.'
    ' "within N days" -> N. "first two weeks" -> 10. A rule with no deadline -> 5.\n'
    '- "topic_key": 1 to 3 lowercase words joined by "_" naming this specific task,'
    " the same way any document would name it,"
    ' for example "vpn_setup", "expense_policy", "meet_mentor".'
    ' Never a generic key like "onboarding_tasks".\n'
    '- "roles": ["All"] unless the text says the task is only for Engineers, Sales,'
    " or Designers; then that role.\n"
    '- "tasks": 1 to 5 short actions.\n'
    '- "quote": copy ONE sentence or ONE list item exactly as it appears on the page,'
    " from its first word to its last word."
    " Never add words from a heading or from another line"
    ' (a deadline that appears in a heading belongs in "day" only).'
    " Never join multiple list items into one sentence."
    " Never reword or paraphrase."
    " Leave out the list number or bullet symbol."
    ' Example: a heading says "Within your first week:" and the next line is'
    ' "2. Order your ID badge from Facilities." — the quote is'
    ' "Order your ID badge from Facilities."'
    " Each station needs a different sentence.\n"
    '- "page": the page number of that sentence.'
)


def _build_prompt(doc_text: str, error_context: str = "") -> str:
    """Build the extraction prompt."""
    retry_note = ""
    if error_context:
        retry_note = (
            f"\n\nPrevious attempt failed with error:\n{error_context}\nPlease fix the JSON.\n"
        )

    return (
        f"{_PROMPT_INTRO}\n\n"
        f"{_PROMPT_WHAT_COUNTS}\n\n"
        f"{_PROMPT_FIELDS}\n\n"
        f"{doc_text}{retry_note}"
    )


# ---------------------------------------------------------------------------
# JSON parsing helpers
# ---------------------------------------------------------------------------


def _parse_json_response(text: str) -> dict | None:
    """Try to parse the model text as JSON.

    For watsonx (which may wrap JSON in prose), extract the first top-level
    JSON object using a brace-balancing scan.
    """
    text = text.strip()
    # Direct parse first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # watsonx-style: find the first '{' and balance braces to extract the JSON block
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


# ---------------------------------------------------------------------------
# Day mapping / clamping
# ---------------------------------------------------------------------------


def _clamp_day(day: Any) -> tuple[int | None, str | None]:
    """Return (day_or_None, reason_or_None).

    Accepts int or any type that can be cast. Returns the value clamped to
    1..14 and a human-readable reason if clamping was needed.
    Returns (None, reason) when day > 14, signalling the station should be dropped.
    """
    try:
        d = int(day)
    except (TypeError, ValueError):
        return 5, f"day '{day}' is not a valid integer; defaulted to 5"

    if d < 1:
        return 1, f"day {d} is below minimum 1; clamped to 1"
    if d > 14:
        return None, f"day {d} is after day 14; station out of scope"
    return d, None


# ---------------------------------------------------------------------------
# Station repair and annotation
# ---------------------------------------------------------------------------

_VALID_LINES = {"tools", "people", "policies"}
_VALID_ROLES = {"All", "Engineer", "Sales", "Designer"}
_TOPIC_KEY_RE = re.compile(r"^[a-z0-9]+(_[a-z0-9]+)*$")


def _repair_station(
    station: dict,
    page_texts: list[dict],
) -> ExtractedStationResult | None:
    """Repair a single station dict and annotate with match score.

    Returns None when the station is out of scope (day > 14).
    Does NOT raise. All issues are recorded in ``review_reason``.
    """
    reasons: list[str] = []

    # --- day validation ---
    raw_day = station.get("day")
    day, day_reason = _clamp_day(raw_day)
    if day is None:
        # day > 14: out of scope, signal caller to drop this station
        return None
    if day_reason:
        reasons.append(day_reason)

    # --- quote matching ---
    quote = str(station.get("quote", "")).strip()
    page = station.get("page", 1)
    try:
        page = int(page)
    except (TypeError, ValueError):
        page = 1
        reasons.append(f"page '{station.get('page')}' is not an integer; defaulted to 1")

    match_result = quote_match(quote, page_texts, page)
    match_score = round(match_result["match"])
    matched_page = match_result["page"]
    source_text = match_result.get("source_text")
    if source_text is not None:
        quote = source_text

    if matched_page != page and match_score >= 90:
        # Safe correction: found verbatim on a different page — fix silently
        page = matched_page
    elif matched_page != page and match_score >= 80:
        # Found on a different page but not verbatim — flag for review
        reasons.append(f"Quote found on page {matched_page} instead of {page} ({match_score}%)")
        page = matched_page
    elif match_score < 80:
        reasons.append(f"Quote match low on page {page} ({match_score}%)")

    # --- roles ---
    roles = station.get("roles", ["All"])
    if not isinstance(roles, list) or not roles:
        roles = ["All"]
        reasons.append("roles was missing or empty; defaulted to ['All']")
    else:
        filtered = [r for r in roles if r in _VALID_ROLES]
        if not filtered:
            filtered = ["All"]
            reasons.append(f"No valid roles in {roles}; defaulted to ['All']")
        roles = filtered

    # --- tasks ---
    tasks = station.get("tasks", [])
    if not isinstance(tasks, list) or not tasks:
        tasks = [station.get("name", "Complete task")]
        reasons.append("tasks was missing or empty; used name as fallback")

    # --- status ---
    status = "needs_review" if reasons else "ok"
    review_reason = "; ".join(reasons) if reasons else None

    result: ExtractedStationResult = {
        "name": str(station.get("name", ""))[:60],
        "line": str(station.get("line", "tools")),
        "day": day,
        "topic_key": str(station.get("topic_key", "")),
        "roles": roles,
        "tasks": [str(t) for t in tasks[:5]],
        "quote": quote,
        "page": page,
        "status": status,
        "review_reason": review_reason,
        "match": match_score,
    }
    raw_label = station.get("label")
    if raw_label is not None:
        result["label"] = str(raw_label)
    return result


# ---------------------------------------------------------------------------
# Duplicate-quote detection
# ---------------------------------------------------------------------------


def _normalise_quote(q: str) -> str:
    """Collapse whitespace for duplicate-quote comparison."""
    return re.sub(r"\s+", " ", q).strip()


def _flag_duplicate_quotes(
    stations: list[ExtractedStationResult],
) -> list[ExtractedStationResult]:
    """Mark later stations that share a quote with an earlier station.

    If two stations from the same document share the same quote (after
    whitespace collapsing), keep both but mark the later one ``needs_review``
    with reason "Same quote as another station".
    """
    seen: dict[str, int] = {}  # normalised quote -> first index
    result: list[ExtractedStationResult] = []
    for idx, station in enumerate(stations):
        norm = _normalise_quote(station.get("quote", ""))
        if norm and norm in seen:
            # Duplicate — upgrade to needs_review
            existing_reason = station.get("review_reason") or ""
            dup_reason = "Same quote as another station"
            combined = "; ".join(r for r in [existing_reason, dup_reason] if r)
            # Build a new dict (TypedDict is a plain dict at runtime)
            updated = dict(station)
            updated["status"] = "needs_review"
            updated["review_reason"] = combined
            result.append(ExtractedStationResult(**updated))  # type: ignore[arg-type]
        else:
            if norm:
                seen[norm] = idx
            result.append(station)
    return result


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def extract_document(parsed_doc: dict) -> DocExtractionResult:
    """Extract onboarding stations from one parsed document.

    Parameters
    ----------
    parsed_doc:
        A ``ParsedDoc`` dict as returned by ``parse_pdf``.

    Returns
    -------
    DocExtractionResult
        Contains stations (annotated with match scores and review status),
        raw model text, timing, and overall status.

    Raises
    ------
    ModelUnreachableError
        Passed up unchanged.
    """
    t0 = time.monotonic()
    filename = parsed_doc.get("filename", "unknown.pdf")
    page_texts: list[dict] = parsed_doc.get("page_texts", [])
    doc_text = _build_doc_text(page_texts, filename)

    # Determine structured-output schema (Ollama only; watsonx caller handles text)
    from pipeline.llm import _provider  # noqa: PLC0415

    use_schema = _provider() == "ollama"

    # --- First attempt ---
    prompt = _build_prompt(doc_text)
    raw_text = generate(
        prompt,
        system=_SYSTEM_PROMPT,
        json_schema=_EXTRACTION_SCHEMA if use_schema else None,
    )

    parsed = _parse_json_response(raw_text)
    issues = validate_doc_extraction(parsed) if parsed is not None else None

    # --- Retry once if top-level parse or validation fails ---
    if parsed is None or (issues and _is_top_level_failure(issues)):
        error_ctx = (
            "Response was not valid JSON."
            if parsed is None
            else "; ".join(f"{i.path}: {i.message}" for i in issues[:3])
        )
        retry_prompt = _build_prompt(doc_text, error_context=error_ctx)
        raw_text = generate(
            retry_prompt,
            system=_SYSTEM_PROMPT,
            json_schema=_EXTRACTION_SCHEMA if use_schema else None,
        )
        parsed = _parse_json_response(raw_text)
        issues = validate_doc_extraction(parsed) if parsed is not None else None

        # Still unusable after retry
        if parsed is None or (issues and _is_top_level_failure(issues)):
            elapsed = round(time.monotonic() - t0, 2)
            result = DocExtractionResult(
                filename=filename,
                status="unusable",
                stations=[],
                raw_model_text=raw_text,
                seconds=elapsed,
                skipped_after_day_14=0,
            )
            _save_result(filename, result)
            return result

    # --- Process each station ---
    raw_stations: list[dict] = parsed.get("stations", []) if parsed else []
    station_results: list[ExtractedStationResult] = []
    skipped_after_day_14 = 0

    for raw_station in raw_stations:
        repaired = _repair_station(raw_station, page_texts)
        if repaired is None:
            skipped_after_day_14 += 1
        else:
            station_results.append(repaired)

    # --- Duplicate quote detection ---
    station_results = _flag_duplicate_quotes(station_results)

    elapsed = round(time.monotonic() - t0, 2)
    result = DocExtractionResult(
        filename=filename,
        status="ok",
        stations=station_results,
        raw_model_text=raw_text,
        seconds=elapsed,
        skipped_after_day_14=skipped_after_day_14,
    )
    _save_result(filename, result)
    return result


def _is_top_level_failure(issues: list) -> bool:
    """Return True if the issues indicate a top-level structure failure.

    Top-level failures are things like missing ``stations`` key or stations
    not being an array — problems that mean the whole response is unusable.
    Individual station field problems are NOT top-level failures.
    """
    for issue in issues:
        path = issue.path
        # Root-level failures or the stations array itself being wrong
        if path in ("(root)", "stations") or not path.startswith("stations["):
            return True
    return False


def _save_result(filename: str, result: DocExtractionResult) -> None:
    """Persist *result* to backend/data/extractions/<stem>.json."""
    stem = Path(filename).stem
    _EXTRACTIONS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = _EXTRACTIONS_DIR / f"{stem}.json"
    out_path.write_text(json.dumps(result, indent=2))
