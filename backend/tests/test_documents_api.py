from __future__ import annotations

from pathlib import Path

import pypdf
import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture()
def pdf_dir(tmp_path: Path, monkeypatch):
    """Create two tiny PDFs and patch documents_dir to return tmp_path."""
    for name, page_count in [("alpha.pdf", 2), ("beta.pdf", 3)]:
        writer = pypdf.PdfWriter()
        for _ in range(page_count):
            writer.add_blank_page(width=72, height=72)
        with open(tmp_path / name, "wb") as f:
            writer.write(f)

    import pipeline.documents as doc_mod

    monkeypatch.setattr(doc_mod, "documents_dir", lambda: tmp_path)
    return tmp_path


def test_list_documents(pdf_dir):
    client = TestClient(app)
    resp = client.get("/api/documents")
    assert resp.status_code == 200
    docs = resp.json()["documents"]
    assert len(docs) == 2
    names = [d["filename"] for d in docs]
    assert names == ["alpha.pdf", "beta.pdf"]
    page_map = {d["filename"]: d["pages"] for d in docs}
    assert page_map["alpha.pdf"] == 2
    assert page_map["beta.pdf"] == 3


def test_file_route_ok(pdf_dir):
    client = TestClient(app)
    resp = client.get("/api/documents/alpha.pdf/file")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert "inline" in resp.headers["content-disposition"]
    assert "alpha.pdf" in resp.headers["content-disposition"]


def test_file_route_unknown(pdf_dir):
    client = TestClient(app)
    resp = client.get("/api/documents/unknown.pdf/file")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Unknown document"


def test_path_traversal_encoded(pdf_dir):
    client = TestClient(app)
    resp = client.get("/api/documents/..%2Fmain.py/file")
    assert resp.status_code == 404


def test_path_traversal_dotdot(pdf_dir):
    client = TestClient(app)
    # FastAPI will decode %2F but we also guard against literal ../
    resp = client.get("/api/documents/../main.py/file")
    # FastAPI routes this as a different path; either 404 or 422 is safe
    assert resp.status_code in (404, 422)
