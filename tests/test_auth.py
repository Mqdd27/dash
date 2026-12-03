import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import app as dash  # noqa: E402

# Not used as a context manager, so the lifespan (collector thread) never starts.
client = TestClient(dash.app)


@pytest.fixture
def token(monkeypatch):
    monkeypatch.setattr(dash, "TOKEN", "s3cret")


def test_no_header_is_401(token):
    r = client.get("/api/stats")
    assert r.status_code == 401 and r.json() == {"error": "unauthorized"}


def test_wrong_token_is_401(token):
    r = client.get("/api/stats", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401 and r.json() == {"error": "unauthorized"}


def test_right_token_passes_and_sets_no_cache(token):
    r = client.get("/api/stats", headers={"Authorization": "Bearer s3cret"})
    assert r.status_code == 200 and "updated" in r.json()
    assert r.headers["cache-control"] == "no-cache"


def test_static_files_skip_the_token(token):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def test_empty_token_lets_api_through(monkeypatch):
    monkeypatch.setattr(dash, "TOKEN", "")
    r = client.get("/api/stats")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
