"""Quote-matching utilities for the onboarding metro pipeline.

Public API
----------
quote_match(quote, page_texts, page) -> {"match": int, "page": int, "source_text": str | None}
    Fuzzy-match *quote* against the per-page text extracted by Docling.
    Returns the best match score (0-100), the page on which it was found,
    and (when score >= 90) the page's own words for the matched span.

    Algorithm
    ---------
    1. Normalise both strings: NFC, map curly quotes and em/en dashes to ASCII,
       remove list markers (digit/bullet at line start or after punctuation),
       collapse whitespace, lower-case.
    2. Split the normalised quote into segments at sentence-ending punctuation.
       If 2+ segments of >= 15 chars remain, score = max(whole_quote_score,
       min(per-segment partial_ratio)). Otherwise score = whole_quote_score.
    3. Try the stated *page* first; scan others only if score < 90.
    4. When score >= 90, return the page's own words for the matched span as
       ``source_text`` (original case, segments joined with " … ").
"""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

_QUOTE_CHARS = {
    "\u2018": "'",  # LEFT SINGLE QUOTATION MARK
    "\u2019": "'",  # RIGHT SINGLE QUOTATION MARK
    "\u201c": '"',  # LEFT DOUBLE QUOTATION MARK
    "\u201d": '"',  # RIGHT DOUBLE QUOTATION MARK
    "\u2032": "'",  # PRIME
    "\u2033": '"',  # DOUBLE PRIME
}

_DASH_CHARS = {
    "\u2013": "-",  # EN DASH
    "\u2014": "-",  # EM DASH
    "\u2015": "-",  # HORIZONTAL BAR
}

_NORMALISE_TABLE = str.maketrans({**_QUOTE_CHARS, **_DASH_CHARS})

# List marker patterns:
#   - at the start of a line (possibly after whitespace): e.g. "1. ", "2) ", "- ", "* ", "• "
#   - after a sentence-ending character (. : ;) plus whitespace: e.g. ". 1. ", ": - "
#   - glued directly to the next word after a line-start or punctuation: e.g. "-introduce"
#
# A marker is: \d{1,2}[.)] or [-*•]
# We only strip it when it is NOT inside a phrase (not preceded by a word char or digit-dash-digit).
_LIST_MARKER_RE = re.compile(
    r"""
    (?:
        # After start-of-line (with optional leading spaces):
        (?:^[ \t]*)
        |
        # After sentence-ending punctuation + whitespace:
        (?<=(?:[.;:]\s))
    )
    (?:\d{1,2}[.)]|[-*\u2022])   # the marker itself
    [ \t]*                        # optional trailing space
    """,
    re.VERBOSE | re.MULTILINE,
)


def _remove_list_markers(text: str) -> str:
    """Remove list markers that begin a line or follow sentence-ending punctuation."""
    return _LIST_MARKER_RE.sub("", text)


def _normalise(text: str, keep_case: bool = False) -> str:
    """Normalise text for fuzzy matching.

    Steps: NFC → map curly quotes/dashes to ASCII → remove list markers →
    collapse whitespace → lower-case (unless keep_case=True).
    """
    text = unicodedata.normalize("NFC", text)
    text = text.translate(_NORMALISE_TABLE)
    text = _remove_list_markers(text)
    text = re.sub(r"\s+", " ", text).strip()
    if not keep_case:
        text = text.lower()
    return text


# ---------------------------------------------------------------------------
# Sentence segmentation
# ---------------------------------------------------------------------------

# Split after sentence punctuation, and around the " … " that joins snapped spans.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;:])\s+|\s*\u2026\s*")


def _split_segments(text: str) -> list[str]:
    """Split normalised text into sentence-like segments (>= 15 chars).

    After the primary split at sentence punctuation, also split a piece at its
    FIRST ", " when the part before the comma has at most 5 words (a heading or
    lead-in such as "within 10 business days").  Both sub-parts go through the
    same 15-character minimum rule.
    """
    raw_parts = _SENTENCE_SPLIT_RE.split(text)
    segments: list[str] = []
    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        # Try splitting at the first ", " when the lead-in is short (<= 5 words)
        comma_idx = part.find(", ")
        if comma_idx != -1:
            lead = part[:comma_idx]
            tail = part[comma_idx + 2 :]
            # Split only when both sides are long enough to be checked, so a
            # short lead-in is never silently left out of the check.
            if len(lead.split()) <= 5 and len(lead) >= 15 and len(tail) >= 15:
                segments.append(lead)
                segments.append(tail)
                continue
        if len(part) >= 15:
            segments.append(part)
    return segments


# ---------------------------------------------------------------------------
# Source-text extraction
# ---------------------------------------------------------------------------


def _widen_to_words(text: str, start: int, end: int) -> tuple[int, int]:
    """Widen a character span [start, end) to whole-word boundaries."""
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    return start, end


_LEADING_TAIL_RE = re.compile(r"^(\S+[.;:])\s+")


def _drop_previous_sentence_tail(text: str, start: int, end: int, segment: str) -> int:
    """Skip a leading word that ends the previous sentence ("walkthrough. Within ...").

    The fuzzy alignment can start one word early and pick up the end of the
    sentence before the quote. Drop that word unless the quote starts with it.
    """
    m = _LEADING_TAIL_RE.match(text[start:end])
    if m and not segment.lower().startswith(m.group(1).lower()):
        return start + m.end()
    return start


def _extract_source_text(
    segments: list[str], page_text_norm: str, page_text_cased: str
) -> str | None:
    """Return the page's own words covering each segment's best alignment.

    Uses fuzz.partial_ratio_alignment to find where each segment sits in the
    page, widens to word boundaries, and joins with " … " in quote order.
    Returns None if the cased copy length differs from the lower-cased one
    (rare unicode edge case).
    """
    if len(page_text_norm) != len(page_text_cased):
        return None

    spans: list[tuple[int, int]] = []
    for seg in segments:
        alignment = fuzz.partial_ratio_alignment(seg, page_text_norm)
        # alignment.dest_start / dest_end is the span in page_text_norm
        s = alignment.dest_start
        e = alignment.dest_end
        s, e = _widen_to_words(page_text_cased, s, e)
        s = _drop_previous_sentence_tail(page_text_cased, s, e, seg)
        spans.append((s, e))

    # Keep quote order, but merge spans that overlap or touch on the page so
    # adjacent sentences read as one passage instead of "A … B".
    merged: list[list[int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1] + 1 and e >= merged[-1][0]:
            merged[-1][0] = min(merged[-1][0], s)
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    pieces = [page_text_cased[s:e].strip() for s, e in merged]
    return " \u2026 ".join(p for p in pieces if p)


# ---------------------------------------------------------------------------
# Score computation
# ---------------------------------------------------------------------------


def _partial(needle: str, page_text: str) -> float:
    """partial_ratio of *needle* inside *page_text*.

    partial_ratio slides the shorter string over the longer one, so a quote
    longer than the page would score the page inside the quote. In that case
    fall back to a plain ratio.
    """
    if len(needle) > len(page_text):
        return fuzz.ratio(needle, page_text)
    return fuzz.partial_ratio(needle, page_text)


def _score_against_page(norm_quote: str, segments: list[str], page_text: str) -> int:
    """Compute the effective match score for norm_quote against page_text.

    If 2+ segments of >= 15 chars: min(segment_scores) — the weakest segment
    determines the score, keeping the check strict (every sentence must be on
    the page). Otherwise: whole_quote_score.
    """
    whole_score = _partial(norm_quote, page_text)
    if len(segments) >= 2:
        seg_scores = [_partial(seg, page_text) for seg in segments]
        return max(whole_score, min(seg_scores))
    return whole_score


# ---------------------------------------------------------------------------
# Public function
# ---------------------------------------------------------------------------


def quote_match(
    quote: str,
    page_texts: list[dict],
    page: int,
) -> dict:
    """Fuzzy-match *quote* against per-page Docling text.

    Parameters
    ----------
    quote:
        The quote string extracted by the model.
    page_texts:
        List of ``{"page": int, "text": str}`` dicts as produced by
        ``parse_pdf`` / ``parse_all``.
    page:
        The page number stated by the model (1-based).

    Returns
    -------
    dict with keys:
        ``"match"``       – best score 0-100 (``int``).
        ``"page"``        – the page number on which the best match was found.
        ``"source_text"`` – the page's own words for the matched span (``str``),
                            or ``None`` when score < 90.
    """
    if not quote or not page_texts:
        return {"match": 0, "page": page, "source_text": None}

    norm_quote = _normalise(quote)
    segments = _split_segments(norm_quote)

    # Build lookups: page_no -> (normalised_lower, normalised_cased)
    page_norm_map: dict[int, str] = {}
    page_cased_map: dict[int, str] = {}
    for pt in page_texts:
        pg = pt["page"]
        raw = pt.get("text", "")
        page_norm_map[pg] = _normalise(raw)
        page_cased_map[pg] = _normalise(raw, keep_case=True)

    # Score the stated page first
    stated_text = page_norm_map.get(page, "")
    stated_score = _score_against_page(norm_quote, segments, stated_text) if stated_text else 0

    if stated_score >= 90:
        src = _extract_source_text(
            segments if len(segments) >= 2 else [norm_quote],
            stated_text,
            page_cased_map.get(page, ""),
        )
        return {"match": stated_score, "page": page, "source_text": src}

    # Stated-page score is below 90 — scan all pages to find the best match
    best_score = stated_score
    best_page = page

    for pg, text in page_norm_map.items():
        if pg == page:
            continue
        score = _score_against_page(norm_quote, segments, text) if text else 0
        if score > best_score:
            best_score = score
            best_page = pg

    if best_score >= 90:
        best_text = page_norm_map.get(best_page, "")
        src = _extract_source_text(
            segments if len(segments) >= 2 else [norm_quote],
            best_text,
            page_cased_map.get(best_page, ""),
        )
        return {"match": best_score, "page": best_page, "source_text": src}

    return {"match": best_score, "page": best_page, "source_text": None}
