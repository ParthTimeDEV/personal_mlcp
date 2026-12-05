"""Stage 4, R5: the Find more sources routes. Offline: fake settings, client and store."""
import importlib.util
import json
import sys
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.testclient import TestClient

from atlas.models import ScoutSettings
from atlas.scout import find_sources as fs

spec = importlib.util.spec_from_file_location("routes_search", Path(__file__).resolve().parent.parent / "web" / "api" / "routes_search.py")
rs = importlib.util.module_from_spec(spec)
sys.modules["routes_search"] = rs
spec.loader.exec_module(rs)


class FakeStore:
    def __init__(self):
        self.files = {}

    def read_json_or_none(self, path):
        return json.loads(json.dumps(self.files[path])) if path in self.files else None

    def write_json(self, path, obj):
        self.files[path] = json.loads(json.dumps(obj))


class FakeClient:
    def __init__(self, left=900):
        self.left = left

    def estimate(self, n, limit=10):
        return 2 * n

    def credits_used_this_month(self):
        return 900 - self.left

    def credits_left_this_month(self):
        return self.left


def setup(monkeypatch, enabled=True, key=True, left=900, store=None):
    store = store or FakeStore()
    monkeypatch.setattr(rs, "_settings", lambda: ScoutSettings(search_enabled=enabled))
    monkeypatch.setattr(rs, "_client", lambda s: FakeClient(left))
    monkeypatch.setattr(rs, "_key_is_set", lambda: key)
    monkeypatch.setattr(rs, "_store", lambda: store)
    monkeypatch.setitem(rs._job, "state", "idle")
    return TestClient(Starlette(routes=rs.routes)), store


def test_credits_show_the_cost_before_a_click(monkeypatch):
    client, _ = setup(monkeypatch)
    body = client.get("/api/search/credits").json()
    assert body["find_cost"] == 10 and body["left_this_month"] == 900 and body["can_find"] is True
    assert "key" not in json.dumps(body).lower().replace("key_set", "")


def test_find_needs_the_confirm_flag(monkeypatch):
    client, _ = setup(monkeypatch)
    assert client.post("/api/sources/find", json={}).status_code == 400


def test_find_is_refused_when_off_without_a_key_or_over_the_cap(monkeypatch):
    for kwargs, text in (({"enabled": False}, "switched off"), ({"key": False}, "No search key"), ({"left": 4}, "more than")):
        client, _ = setup(monkeypatch, **kwargs)
        r = client.post("/api/sources/find", json={"confirm": True})
        assert r.status_code == 409 and text in r.json()["error"]


def test_find_runs_in_the_background_and_the_shortlist_is_returned(monkeypatch):
    client, store = setup(monkeypatch)
    monkeypatch.setattr(rs, "_run_find", lambda s, c: store.write_json(fs.SHORTLIST_PATH, {"generated_at": "x", "queries": [], "credits_used": 10, "candidates": []}))
    r = client.post("/api/sources/find", json={"confirm": True})
    assert r.status_code == 202 and r.json()["estimate"] == 10
    for _ in range(50):
        got = client.get("/api/sources/shortlist").json()
        if got["state"] == "idle":
            break
        time.sleep(0.05)
    assert got["state"] == "idle" and got["shortlist"]["credits_used"] == 10


def test_a_failed_search_gives_a_plain_message(monkeypatch):
    client, _ = setup(monkeypatch)
    def boom(s, c):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(rs, "_run_find", boom)
    client.post("/api/sources/find", json={"confirm": True})
    for _ in range(50):
        got = client.get("/api/sources/shortlist").json()
        if got["state"] != "running":
            break
        time.sleep(0.05)
    assert got["state"] == "failed" and "secret detail" not in got["error"]


def test_add_needs_a_name_and_a_known_candidate(monkeypatch):
    client, _ = setup(monkeypatch)
    assert client.post("/api/sources/add", json={"candidate_id": "x"}).status_code == 400
    monkeypatch.setattr(fs, "add_to_sources", lambda cid, by: (_ for _ in ()).throw(KeyError(cid)))
    assert client.post("/api/sources/add", json={"candidate_id": "x", "by": "Ragini"}).status_code == 404


def test_add_works(monkeypatch):
    client, _ = setup(monkeypatch)
    seen = []
    monkeypatch.setattr(fs, "add_to_sources", lambda cid, by: seen.append((cid, by)))
    r = client.post("/api/sources/add", json={"candidate_id": "abc", "by": "Ragini"})
    assert r.json()["added"] is True and seen == [("abc", "Ragini")]
