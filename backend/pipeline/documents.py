from __future__ import annotations

import json
import re
from pathlib import Path

_BACKEND = Path(__file__).parent.parent
SAMPLE_DIR = _BACKEND / "data" / "pdfs"
UPLOAD_DIR = _BACKEND / "data" / "uploads"

# State file and parse cache are module-level so tests can monkeypatch them.
_STATE_FILE = _BACKEND / "data" / "active_set.json"
_CACHE_DIR = _BACKEND / "data" / "parsed"

_MAX_FILES = 10
_MAX_SIZE = 15 * 1024 * 1024  # 15 MB


def active_set() -> str:
    """Return 'sample' or 'uploaded'.  Missing file defaults to 'sample'."""
    try:
        return json.loads(_STATE_FILE.read_text()).get("set", "sample")
    except (FileNotFoundError, json.JSONDecodeError):
        return "sample"


def _set_active(value: str) -> None:
    _STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _STATE_FILE.write_text(json.dumps({"set": value}))


def _clear_cache() -> None:
    """Delete every *.json in the parse cache folder."""
    if _CACHE_DIR.exists():
        for f in _CACHE_DIR.glob("*.json"):
            f.unlink(missing_ok=True)


def documents_dir() -> Path:
    """Return the directory that holds source PDFs.

    Returns UPLOAD_DIR when active set is 'uploaded' and it contains at least
    one PDF; falls back to SAMPLE_DIR otherwise.
    """
    if active_set() == "uploaded":
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        if any(UPLOAD_DIR.glob("*.pdf")):
            return UPLOAD_DIR
    return SAMPLE_DIR


def _safe_name(raw: str, existing: set[str]) -> str:
    """Sanitize a filename: keep letters/digits/._-, spaces become _, unique."""
    stem = Path(raw).stem
    # Replace spaces with underscore, strip everything else unsafe
    stem = stem.replace(" ", "_")
    stem = re.sub(r"[^A-Za-z0-9._\-]", "", stem)
    if not stem:
        stem = "document"
    name = stem + ".pdf"
    # Make unique
    if name in existing:
        i = 1
        while f"{stem}_{i}.pdf" in existing:
            i += 1
        name = f"{stem}_{i}.pdf"
    return name


def save_uploads(files: list[tuple[str, bytes]]) -> list[str]:
    """Validate and persist uploaded PDFs.

    Args:
        files: list of (original_filename, raw_bytes) pairs.

    Returns:
        List of stored filenames.

    Raises:
        ValueError: if any validation check fails. Nothing is changed on error.
    """
    if not files:
        raise ValueError("At least one PDF file is required.")
    if len(files) > _MAX_FILES:
        raise ValueError(f"At most {_MAX_FILES} files may be uploaded at once; got {len(files)}.")

    # Validate all files before writing anything.
    for original_name, data in files:
        if not original_name.lower().endswith(".pdf"):
            raise ValueError(f"File '{original_name}' is not a PDF (.pdf extension required).")
        if not data.startswith(b"%PDF"):
            raise ValueError(
                f"File '{original_name}' does not appear to be a valid PDF (missing %PDF header)."
            )
        if len(data) > _MAX_SIZE:
            raise ValueError(
                f"File '{original_name}' exceeds the 15 MB limit "
                f"({len(data) // (1024 * 1024)} MB)."
            )

    # Build safe names (uniqueness within this upload set).
    safe_names: list[str] = []
    seen: set[str] = set()
    for original_name, _ in files:
        name = _safe_name(original_name, seen)
        safe_names.append(name)
        seen.add(name)

    # Replace previous uploads atomically: clear then write.
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for existing in UPLOAD_DIR.glob("*.pdf"):
        existing.unlink(missing_ok=True)

    for name, (_, data) in zip(safe_names, files):
        (UPLOAD_DIR / name).write_bytes(data)

    _set_active("uploaded")
    _clear_cache()
    return safe_names


def use_samples() -> None:
    """Delete uploaded files, switch back to the sample set, clear parse cache."""
    if UPLOAD_DIR.exists():
        for f in UPLOAD_DIR.glob("*.pdf"):
            f.unlink(missing_ok=True)
    _set_active("sample")
    _clear_cache()


def list_documents() -> list[dict]:
    """Return every *.pdf in documents_dir(), sorted by name."""
    import pypdf

    results = []
    for pdf_file in sorted(documents_dir().glob("*.pdf")):
        pages = None
        try:
            reader = pypdf.PdfReader(str(pdf_file))
            pages = len(reader.pages)
        except Exception:
            pass
        results.append(
            {
                "filename": pdf_file.name,
                "pages": pages,
                "size_bytes": pdf_file.stat().st_size,
            }
        )
    return results


def pdf_path(filename: str) -> Path | None:
    """Return the Path only if filename is a known PDF name (no path traversal)."""
    if "/" in filename or "\\" in filename or ".." in filename:
        return None
    known = {d["filename"] for d in list_documents()}
    if filename not in known:
        return None
    return documents_dir() / filename
