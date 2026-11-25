"""Tests for the HR PDF upload API.

Uses FastAPI TestClient; monkeypatches module-level paths in pipeline.documents
so nothing touches the real data/uploads or data/parsed directories.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pypdf
import pytest
from fastapi.testclient import TestClient

from main import app

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_pdf(page_count: int = 1) -> bytes:
    """Return raw bytes of a minimal valid PDF with blank pages."""
    writer = pypdf.PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=72, height=72)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _multipart_files(specs: list[tuple[str, bytes]]):
    """Build the 'files' list for TestClient multipart upload."""
    return [("files", (name, data, "application/pdf")) for name, data in specs]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def patched(tmp_path: Path, monkeypatch):
    """Patch all module-level paths in pipeline.documents to tmp_path."""
    import pipeline.documents as doc_mod

    upload_dir = tmp_path / "uploads"
    cache_dir = tmp_path / "parsed"
    state_file = tmp_path / "active_set.json"

    upload_dir.mkdir()
    cache_dir.mkdir()

    monkeypatch.setattr(doc_mod, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(doc_mod, "_STATE_FILE", state_file)
    monkeypatch.setattr(doc_mod, "_CACHE_DIR", cache_dir)

    # Seed the cache with a fake JSON so we can verify it gets cleared.
    (cache_dir / "old.json").write_text('{"filename": "old.pdf"}')

    return {
        "upload_dir": upload_dir,
        "cache_dir": cache_dir,
        "state_file": state_file,
        "tmp_path": tmp_path,
    }


# ---------------------------------------------------------------------------
# Upload tests
# ---------------------------------------------------------------------------


def test_upload_two_pdfs(patched):
    """Uploading two valid PDFs returns 200 with set='uploaded' and both listed."""
    client = TestClient(app)
    pdf_a = _make_pdf(2)
    pdf_b = _make_pdf(3)

    resp = client.post(
        "/api/documents",
        files=_multipart_files([("alpha.pdf", pdf_a), ("beta.pdf", pdf_b)]),
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["set"] == "uploaded"
    names = [d["filename"] for d in body["documents"]]
    assert "alpha.pdf" in names
    assert "beta.pdf" in names
    pages = {d["filename"]: d["pages"] for d in body["documents"]}
    assert pages["alpha.pdf"] == 2
    assert pages["beta.pdf"] == 3


def test_upload_txt_rejected(patched):
    """A .txt file must be rejected with 400 and the upload folder stays empty."""
    upload_dir: Path = patched["upload_dir"]
    client = TestClient(app)

    resp = client.post(
        "/api/documents",
        files=[("files", ("readme.txt", b"hello world", "text/plain"))],
    )

    assert resp.status_code == 400
    assert "detail" in resp.json()
    # Nothing should have been written.
    assert list(upload_dir.glob("*.pdf")) == []


def test_upload_fake_pdf_rejected(patched):
    """A file with .pdf extension but wrong header must be rejected with 400."""
    upload_dir: Path = patched["upload_dir"]
    client = TestClient(app)

    resp = client.post(
        "/api/documents",
        files=_multipart_files([("not_a_pdf.pdf", b"PK\x03\x04fake zip content")]),
    )

    assert resp.status_code == 400
    assert "detail" in resp.json()
    assert list(upload_dir.glob("*.pdf")) == []


def test_upload_11_files_rejected(patched):
    """Uploading 11 files must be rejected with 400."""
    upload_dir: Path = patched["upload_dir"]
    client = TestClient(app)
    pdf = _make_pdf(1)

    resp = client.post(
        "/api/documents",
        files=_multipart_files([(f"doc{i}.pdf", pdf) for i in range(11)]),
    )

    assert resp.status_code == 400
    assert list(upload_dir.glob("*.pdf")) == []


def test_unsafe_name_sanitized(patched):
    """A filename like '../evil name.pdf' is stored as a safe name inside upload_dir."""
    upload_dir: Path = patched["upload_dir"]
    client = TestClient(app)
    pdf = _make_pdf(1)

    resp = client.post(
        "/api/documents",
        files=_multipart_files([("../evil name.pdf", pdf)]),
    )

    assert resp.status_code == 200
    stored = list(upload_dir.glob("*.pdf"))
    assert len(stored) == 1
    stored_name = stored[0].name
    # Must be safe: no path separators, no ".."
    assert "/" not in stored_name
    assert "\\" not in stored_name
    assert ".." not in stored_name
    assert stored[0].parent == upload_dir


def test_cache_cleared_on_upload(patched):
    """The parse cache folder is emptied when new PDFs are uploaded."""
    cache_dir: Path = patched["cache_dir"]
    # Confirm seed file exists before upload.
    assert (cache_dir / "old.json").exists()

    client = TestClient(app)
    resp = client.post(
        "/api/documents",
        files=_multipart_files([("doc.pdf", _make_pdf())]),
    )

    assert resp.status_code == 200
    assert not any(cache_dir.glob("*.json"))


# ---------------------------------------------------------------------------
# Reset tests
# ---------------------------------------------------------------------------


def test_reset_returns_sample_set(patched):
    """POST /api/documents/reset switches back to 'sample' and removes uploads."""
    upload_dir: Path = patched["upload_dir"]
    client = TestClient(app)

    # First upload something.
    client.post(
        "/api/documents",
        files=_multipart_files([("doc.pdf", _make_pdf())]),
    )
    assert any(upload_dir.glob("*.pdf"))

    resp = client.post("/api/documents/reset")
    assert resp.status_code == 200
    body = resp.json()
    assert body["set"] == "sample"
    # Uploads should be gone.
    assert not any(upload_dir.glob("*.pdf"))


def test_cache_cleared_on_reset(patched):
    """The parse cache is emptied on reset."""
    cache_dir: Path = patched["cache_dir"]

    # Upload first so there is something to reset.
    client = TestClient(app)
    client.post(
        "/api/documents",
        files=_multipart_files([("doc.pdf", _make_pdf())]),
    )

    # Plant a fresh cache file to simulate a parse run after upload.
    (cache_dir / "new.json").write_text('{"filename": "doc.pdf"}')

    client.post("/api/documents/reset")
    assert not any(cache_dir.glob("*.json"))


# ---------------------------------------------------------------------------
# Fallback test
# ---------------------------------------------------------------------------


def test_documents_dir_falls_back_to_samples_when_upload_empty(patched, monkeypatch):
    """documents_dir() returns SAMPLE_DIR when the uploaded folder is empty."""
    import pipeline.documents as doc_mod

    # Force active_set to "uploaded" but leave the upload folder empty.
    patched["state_file"].write_text(json.dumps({"set": "uploaded"}))

    result = doc_mod.documents_dir()
    assert result == doc_mod.SAMPLE_DIR


# ---------------------------------------------------------------------------
# GET /api/documents now returns "set"
# ---------------------------------------------------------------------------


def test_get_documents_returns_set(patched):
    """GET /api/documents now includes the 'set' field."""
    client = TestClient(app)
    resp = client.get("/api/documents")
    assert resp.status_code == 200
    assert "set" in resp.json()
