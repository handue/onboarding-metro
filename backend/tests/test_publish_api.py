from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import main

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_PUBLISHED_MAP", tmp_path / "published_map.json")
    return TestClient(main.app)


def test_get_before_publish_returns_404(client):
    resp = client.get("/api/map")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "No published map yet"


def test_post_valid_map_publishes(client, tmp_path, monkeypatch):
    # tmp_path / published_map.json is set via the fixture
    published_path = tmp_path / "published_map.json"
    monkeypatch.setattr(main, "_PUBLISHED_MAP", published_path)

    valid_map = json.loads((FIXTURES / "valid_map.json").read_text())
    resp = client.post("/api/publish", json=valid_map)

    assert resp.status_code == 200
    body = resp.json()
    assert body["published"] is True
    assert body["stations"] == len(valid_map["stations"])
    assert published_path.exists()


def test_get_after_publish_returns_same_stations(client, tmp_path, monkeypatch):
    published_path = tmp_path / "published_map.json"
    monkeypatch.setattr(main, "_PUBLISHED_MAP", published_path)

    valid_map = json.loads((FIXTURES / "valid_map.json").read_text())
    client.post("/api/publish", json=valid_map)

    resp = client.get("/api/map")
    assert resp.status_code == 200
    assert len(resp.json()["stations"]) == len(valid_map["stations"])


def test_post_invalid_map_returns_422_no_file(client, tmp_path, monkeypatch):
    published_path = tmp_path / "published_map.json"
    monkeypatch.setattr(main, "_PUBLISHED_MAP", published_path)

    # Missing 'stations' key — should fail validation
    resp = client.post("/api/publish", json={"version": 1, "lines": []})

    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert isinstance(detail, list)
    assert len(detail) > 0
    # Each issue must have a path field
    assert "path" in detail[0]
    assert not published_path.exists()


def test_last_map_404_then_200(tmp_path, monkeypatch):
    import json as _json

    from fastapi.testclient import TestClient

    import main

    monkeypatch.setattr(main, "_EXTRACTED_MAP", tmp_path / "extracted_map.json")
    monkeypatch.setattr(main, "_EVAL_SUMMARY", tmp_path / "summary.json")
    client = TestClient(main.app)
    assert client.get("/api/last-map").status_code == 404
    (tmp_path / "extracted_map.json").write_text(_json.dumps({"stations": []}))
    res = client.get("/api/last-map")
    assert res.status_code == 200
    assert res.json() == {"map": {"stations": []}, "eval": None}
