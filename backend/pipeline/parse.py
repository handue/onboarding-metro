"""Docling PDF parse pipeline.

Public API
----------
parse_pdf(path, timeout_seconds) -> ParsedDoc
    Parse a single PDF with Docling and return structured text.
    Always tries a live parse first. On success, writes the cache.
    On failure (exception or timeout), falls back to the cache if present.

parse_all() -> Generator[dict, None, None]
    Yield progress events for all PDFs in backend/data/pdfs/, sorted by name.

ParsedDoc shape
---------------
{
    "filename": str,          # e.g. "IT_Setup_Guide.pdf"
    "pages": int,
    "markdown": str,          # full Docling markdown
    "page_texts": [           # 1-based, real per-page text from Docling
        {"page": int, "text": str},
        ...
    ],
    "status": "parsed" | "cached" | "error",
    "cached": bool,
    "error": str | None,
}

Note: this module must NOT import llm.py or any model SDK.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import TypedDict

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_BACKEND = Path(__file__).parent.parent
_PDFS_DIR = _BACKEND / "data" / "pdfs"
_CACHE_DIR = _BACKEND / "data" / "parsed"

DEFAULT_TIMEOUT = 120  # seconds per document


# ---------------------------------------------------------------------------
# TypedDict for the ParsedDoc structure
# ---------------------------------------------------------------------------


class PageText(TypedDict):
    page: int
    text: str


class ParsedDoc(TypedDict):
    filename: str
    pages: int
    markdown: str
    page_texts: list[PageText]
    status: str
    cached: bool
    error: str | None


# ---------------------------------------------------------------------------
# Docling converter — built once at module level (lazy, thread-safe init)
# ---------------------------------------------------------------------------

_converter = None
_converter_lock = threading.Lock()


def _get_converter():
    global _converter  # noqa: PLW0603
    if _converter is None:
        with _converter_lock:
            if _converter is None:
                from docling.datamodel.pipeline_options import PdfPipelineOptions
                from docling.document_converter import DocumentConverter, PdfFormatOption

                pipeline_opts = PdfPipelineOptions()
                pipeline_opts.do_ocr = False
                pipeline_opts.do_table_structure = True

                _converter = DocumentConverter(
                    format_options={
                        "pdf": PdfFormatOption(pipeline_options=pipeline_opts),
                    }
                )
    return _converter


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------


def _cache_path(stem: str) -> Path:
    return _CACHE_DIR / f"{stem}.json"


def _read_cache(stem: str) -> ParsedDoc | None:
    p = _cache_path(stem)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


def _write_cache(stem: str, doc: ParsedDoc) -> None:
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    _cache_path(stem).write_text(json.dumps(doc, indent=2))


# ---------------------------------------------------------------------------
# Live parse (runs in a thread so it can be cancelled via timeout)
# ---------------------------------------------------------------------------


def _live_parse(path: Path) -> ParsedDoc:
    """Run Docling synchronously and return a ParsedDoc (no caching here)."""
    converter = _get_converter()
    result = converter.convert(str(path))
    doc = result.document

    markdown = doc.export_to_markdown()

    # Build per-page text from Docling's page-level content
    page_texts: list[PageText] = []
    num_pages = len(doc.pages)
    for page_no in sorted(doc.pages.keys()):
        page_md_parts: list[str] = []
        for item, _ in doc.iterate_items():
            # Each item has a prov (provenance) list with page references
            for prov in getattr(item, "prov", []):
                if getattr(prov, "page_no", None) == page_no:
                    text = getattr(item, "text", None)
                    if text:
                        page_md_parts.append(text)
                    break
        page_texts.append({"page": page_no, "text": "\n".join(page_md_parts)})

    return ParsedDoc(
        filename=path.name,
        pages=num_pages,
        markdown=markdown,
        page_texts=page_texts,
        status="parsed",
        cached=False,
        error=None,
    )


# ---------------------------------------------------------------------------
# Public: parse_pdf
# ---------------------------------------------------------------------------


def parse_pdf(path: Path | str, timeout_seconds: int = DEFAULT_TIMEOUT) -> ParsedDoc:
    """Parse *path* with Docling. Write cache on success; fall back on failure."""
    path = Path(path)
    stem = path.stem

    result: list[ParsedDoc] = []
    exc: list[BaseException] = []

    def _worker() -> None:
        try:
            result.append(_live_parse(path))
        except Exception as e:
            exc.append(e)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout_seconds)

    if t.is_alive():
        # Timeout — treat as failure
        cached = _read_cache(stem)
        if cached is not None:
            cached["status"] = "cached"
            cached["cached"] = True
            cached["error"] = f"timeout after {timeout_seconds}s"
            return cached
        return ParsedDoc(
            filename=path.name,
            pages=0,
            markdown="",
            page_texts=[],
            status="error",
            cached=False,
            error=f"timeout after {timeout_seconds}s",
        )

    if exc:
        # Live parse failed
        cached = _read_cache(stem)
        if cached is not None:
            cached["status"] = "cached"
            cached["cached"] = True
            cached["error"] = str(exc[0])
            return cached
        return ParsedDoc(
            filename=path.name,
            pages=0,
            markdown="",
            page_texts=[],
            status="error",
            cached=False,
            error=str(exc[0]),
        )

    # Success — write cache and return
    doc = result[0]
    _write_cache(stem, doc)
    return doc


# ---------------------------------------------------------------------------
# Public: parse_all (generator)
# ---------------------------------------------------------------------------


def parse_all(
    pdfs_dir: Path | None = None,
    timeout_seconds: int = DEFAULT_TIMEOUT,
) -> Generator[dict, None, None]:
    """Yield progress dicts for all PDFs in *pdfs_dir* (sorted by name).

    Yielded event shapes:
        {"type": "start", "total": N}
        {"type": "doc_started", "filename": ..., "index": i}
        {"type": "doc_done", "filename": ..., "index": i, "pages": N,
         "status": "parsed|cached|error", "cached": bool,
         "seconds": float, "error": None | "..."}
        {"type": "done", "parsed": k, "cached": c, "errors": e, "seconds": total}
    """
    if pdfs_dir is None:
        from pipeline.documents import documents_dir  # noqa: PLC0415

        pdfs_dir = documents_dir()

    pdfs = sorted(Path(pdfs_dir).glob("*.pdf"))
    total = len(pdfs)
    yield {"type": "start", "total": total}

    parsed_count = 0
    cached_count = 0
    error_count = 0
    overall_start = time.monotonic()

    for i, pdf_path in enumerate(pdfs):
        yield {"type": "doc_started", "filename": pdf_path.name, "index": i}
        t0 = time.monotonic()
        doc = parse_pdf(pdf_path, timeout_seconds=timeout_seconds)
        elapsed = round(time.monotonic() - t0, 2)

        if doc["status"] == "parsed":
            parsed_count += 1
        elif doc["status"] == "cached":
            cached_count += 1
        else:
            error_count += 1

        yield {
            "type": "doc_done",
            "filename": doc["filename"],
            "index": i,
            "pages": doc["pages"],
            "status": doc["status"],
            "cached": doc["cached"],
            "seconds": elapsed,
            "error": doc.get("error"),
        }

    total_seconds = round(time.monotonic() - overall_start, 2)
    yield {
        "type": "done",
        "parsed": parsed_count,
        "cached": cached_count,
        "errors": error_count,
        "seconds": total_seconds,
    }
