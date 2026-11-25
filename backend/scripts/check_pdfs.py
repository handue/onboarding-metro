"""Verify the five Northwind Labs sample PDFs against ground_truth.json.

Checks (exit non-zero on any failure):
  1. Exactly the 5 required file names exist in backend/data/pdfs/.
  2. Each PDF has 2-4 pages.
  3. Every page has extractable text (non-empty after strip).
  4. Every ground-truth quote is found on its stated page
     (comparison is done after collapsing all whitespace to single spaces).
  5. Every ground-truth conflict's a and b refer to a station topic_key
     and document that exist in the ground truth.
  6. The number of stations is between 14 and 18 (inclusive).
  7. There are exactly 3 conflicts.

Run from the repo root:
    backend/.venv/bin/python backend/scripts/check_pdfs.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pypdf import PdfReader  # type: ignore[import-untyped]

PDFS_DIR = Path(__file__).parent.parent / "data" / "pdfs"
GT_PATH = Path(__file__).parent.parent / "eval" / "ground_truth.json"

REQUIRED_FILES = [
    "Employee_Handbook.pdf",
    "IT_Setup_Guide.pdf",
    "Security_Policy.pdf",
    "Benefits_Overview.pdf",
    "Team_Directory.pdf",
]

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"  FAIL: {msg}")


def ok(msg: str) -> None:
    print(f"  OK:   {msg}")


def collapse(text: str) -> str:
    """Collapse all runs of whitespace (including newlines) to a single space."""
    return re.sub(r"\s+", " ", text).strip()


def main() -> None:
    print("=" * 60)
    print("check_pdfs.py — Northwind Labs PDF verification")
    print("=" * 60)

    # ------------------------------------------------------------------
    # Load ground truth
    # ------------------------------------------------------------------
    if not GT_PATH.exists():
        fail(f"ground_truth.json not found at {GT_PATH}")
        sys.exit(1)

    with GT_PATH.open() as f:
        gt = json.load(f)

    stations = gt.get("stations", [])
    conflicts = gt.get("conflicts", [])

    # ------------------------------------------------------------------
    # Check 1: exactly 5 required files exist
    # ------------------------------------------------------------------
    print("\n[1] Required PDF files")
    for name in REQUIRED_FILES:
        path = PDFS_DIR / name
        if path.exists():
            ok(f"{name} exists")
        else:
            fail(f"{name} is missing from {PDFS_DIR}")

    present = {p.name for p in PDFS_DIR.glob("*.pdf")}
    extra = present - set(REQUIRED_FILES)
    if extra:
        fail(f"Unexpected PDF files found: {sorted(extra)}")
    else:
        ok("No unexpected PDF files")

    # ------------------------------------------------------------------
    # Check 2 & 3: page count (2-4) and extractable text; build page cache
    # ------------------------------------------------------------------
    print("\n[2+3] Page counts and extractable text")
    page_texts: dict[str, dict[int, str]] = {}

    for name in REQUIRED_FILES:
        path = PDFS_DIR / name
        if not path.exists():
            continue
        reader = PdfReader(str(path))
        n = len(reader.pages)
        if 2 <= n <= 4:
            ok(f"{name}: {n} pages")
        else:
            fail(f"{name}: {n} pages (expected 2-4)")

        pages: dict[int, str] = {}
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            page_num = i + 1
            if text.strip():
                ok(f"  {name} page {page_num}: text extractable ({len(text)} chars)")
            else:
                fail(f"  {name} page {page_num}: no extractable text")
            pages[page_num] = text
        page_texts[name] = pages

    # ------------------------------------------------------------------
    # Check 4: every ground-truth quote is found on its stated page
    # ------------------------------------------------------------------
    print("\n[4] Ground-truth quotes")
    for station in stations:
        for src in station.get("sources", []):
            doc = src["doc"]
            page = src["page"]
            quote = src["quote"]

            if doc not in page_texts:
                fail(f"Quote check skipped — {doc} not loaded")
                continue
            if page not in page_texts[doc]:
                fail(
                    f"[{station['topic_key']}] page {page} does not exist in {doc} "
                    f"(doc has {len(page_texts[doc])} pages)"
                )
                continue

            page_text_collapsed = collapse(page_texts[doc][page])
            quote_collapsed = collapse(quote)

            if quote_collapsed in page_text_collapsed:
                ok(f"[{station['topic_key']}] quote found in {doc} p{page}")
            else:
                fail(
                    f"[{station['topic_key']}] quote NOT found in {doc} p{page}.\n"
                    f"    Quote: {quote_collapsed[:100]}"
                )

    # ------------------------------------------------------------------
    # Check 5: conflict a/b refer to existing stations and documents
    # ------------------------------------------------------------------
    print("\n[5] Conflict references")
    station_map: dict[str, set[str]] = {}
    for s in stations:
        docs_in_station = {src["doc"] for src in s.get("sources", [])}
        station_map[s["topic_key"]] = docs_in_station

    for i, conflict in enumerate(conflicts):
        tk = conflict["topic_key"]
        a_doc = conflict["a"]["doc"]
        b_doc = conflict["b"]["doc"]

        if tk not in station_map:
            fail(f"Conflict {i}: topic_key '{tk}' not found in stations")
            continue
        ok(f"Conflict {i}: topic_key '{tk}' exists in stations")

        if a_doc in station_map[tk]:
            ok(f"Conflict {i}: a.doc '{a_doc}' exists for topic '{tk}'")
        else:
            fail(
                f"Conflict {i}: a.doc '{a_doc}' not found in sources for topic '{tk}' "
                f"(available: {sorted(station_map[tk])})"
            )

        if b_doc in station_map[tk]:
            ok(f"Conflict {i}: b.doc '{b_doc}' exists for topic '{tk}'")
        else:
            fail(
                f"Conflict {i}: b.doc '{b_doc}' not found in sources for topic '{tk}' "
                f"(available: {sorted(station_map[tk])})"
            )

    # ------------------------------------------------------------------
    # Check 6: station count between 14 and 18
    # ------------------------------------------------------------------
    print("\n[6] Station count")
    n_stations = len(stations)
    if 14 <= n_stations <= 18:
        ok(f"{n_stations} stations (between 14 and 18)")
    else:
        fail(f"{n_stations} stations (expected 14-18)")

    # ------------------------------------------------------------------
    # Check 7: exactly 3 conflicts
    # ------------------------------------------------------------------
    print("\n[7] Conflict count")
    n_conflicts = len(conflicts)
    if n_conflicts == 3:
        ok(f"{n_conflicts} conflicts (exactly 3)")
    else:
        fail(f"{n_conflicts} conflicts (expected exactly 3)")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    if failures:
        print(f"RESULT: {len(failures)} failure(s)")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    else:
        print(f"RESULT: All checks passed ({n_stations} stations, {n_conflicts} conflicts)")
        sys.exit(0)


if __name__ == "__main__":
    main()
