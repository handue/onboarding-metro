"""Run the real parse_all() on the 5 sample PDFs and verify ground-truth quotes.

Usage:
    backend/.venv/bin/python backend/scripts/parse_samples.py

For each document prints:
    - pages, seconds, status
    - whether every ground-truth quote for that document is found in the
      Docling page_texts of its stated page (after collapsing whitespace)

Exits non-zero if any document fails to parse or any quote is missing.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Ensure backend/ is on sys.path so pipeline imports work
# ---------------------------------------------------------------------------

_BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_BACKEND))

from pipeline.parse import parse_all  # noqa: E402

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_EVAL = _BACKEND / "eval" / "ground_truth.json"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _collapse(text: str) -> str:
    """Collapse all whitespace (including newlines) to single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def _quote_in_page(quote: str, page_text: str) -> bool:
    """Return True if the collapsed quote appears in the collapsed page text."""
    return _collapse(quote) in _collapse(page_text)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    ground_truth = json.loads(_EVAL.read_text())

    # Build lookup: doc_stem -> list[{page, quote}]
    quotes_by_doc: dict[str, list[dict]] = {}
    for station in ground_truth["stations"]:
        for src in station.get("sources", []):
            stem = Path(src["doc"]).stem
            quotes_by_doc.setdefault(stem, []).append({"page": src["page"], "quote": src["quote"]})

    total_quotes = sum(len(v) for v in quotes_by_doc.values())
    found_quotes = 0
    missing_quotes: list[dict] = []
    doc_errors: list[str] = []

    print("=" * 72)
    print("Docling parse_samples run")
    print("=" * 72)

    for event in parse_all():
        if event["type"] == "start":
            print(f"\nParsing {event['total']} PDFs …\n")
        elif event["type"] == "doc_started":
            print(f"  → {event['filename']} …", end="", flush=True)
        elif event["type"] == "doc_done":
            fname = event["filename"]
            status = event["status"]
            pages = event["pages"]
            secs = event["seconds"]
            error = event.get("error")
            cached = event["cached"]

            cached_label = " [cached]" if cached else ""
            print(f" {status}{cached_label}  pages={pages}  {secs}s")

            if status == "error":
                doc_errors.append(f"{fname}: {error}")
                continue

            # Build page_text lookup for this document
            from pipeline.parse import _read_cache  # noqa: PLC0415

            stem = Path(fname).stem
            cached_doc = _read_cache(stem)
            if cached_doc is None:
                doc_errors.append(f"{fname}: parse succeeded but cache not found")
                continue

            page_text_map: dict[int, str] = {
                pt["page"]: pt["text"] for pt in cached_doc.get("page_texts", [])
            }

            doc_quotes = quotes_by_doc.get(stem, [])
            doc_found = 0
            for q in doc_quotes:
                page_no = q["page"]
                quote = q["quote"]
                page_text = page_text_map.get(page_no, "")
                if _quote_in_page(quote, page_text):
                    doc_found += 1
                    found_quotes += 1
                else:
                    missing_quotes.append(
                        {
                            "doc": fname,
                            "page": page_no,
                            "quote": quote[:80] + ("…" if len(quote) > 80 else ""),
                            "page_text_snippet": _collapse(page_text)[:200],
                        }
                    )

            if doc_quotes:
                print(f"       quotes: {doc_found}/{len(doc_quotes)} found in page_texts")

        elif event["type"] == "done":
            total_secs = event["seconds"]
            print(
                f"\nTotals — parsed={event['parsed']}  cached={event['cached']}"
                f"  errors={event['errors']}  total={total_secs}s"
            )

    print("\n" + "=" * 72)
    print(f"Quote check: {found_quotes}/{total_quotes} ground-truth quotes found in page_texts")
    print("=" * 72)

    if missing_quotes:
        print("\nMISSING QUOTES:")
        for mq in missing_quotes:
            print(f"\n  Doc:   {mq['doc']}  page {mq['page']}")
            print(f"  Quote: {mq['quote']}")
            print(f"  Page text snippet: {mq['page_text_snippet']}")

    if doc_errors:
        print("\nDOCUMENT ERRORS:")
        for err in doc_errors:
            print(f"  {err}")

    # Exit non-zero on any failure
    if doc_errors or missing_quotes:
        sys.exit(1)

    print("\nAll documents parsed and all quotes found. ✓")


if __name__ == "__main__":
    main()
