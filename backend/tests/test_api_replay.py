"""Every endpoint of the replay module, through the real application."""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from barrel.analytics import decisions as D
from barrel.api.deps import repo_at
from barrel.api.main import create_app
from barrel.config import get_settings
from barrel.ingest.fallback import FILE, build_reference_set
from barrel.store.curated import CuratedStore
from barrel.store.repo import Repo

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def own_log(monkeypatch, tmp_path):
    """The decision log of a test lives in its own folder, never in the user's."""
    monkeypatch.setattr(D, "get_settings", lambda: SimpleNamespace(user_dir=tmp_path, public=False))
    return tmp_path / "replay" / "decisions.json"


def test_the_router_loads(client):
    assert "replay" not in client.app.state.failed_routers
    paths = client.get("/api/openapi.json").json()["paths"]
    assert {"/api/events", "/api/events/moves", "/api/events/{event_id}", "/api/replay/frames", "/api/replay/decisions", "/api/replay/decisions/{decision_id}/reveal",
            "/api/autopsy/{event_id}"} <= set(paths)
    assert set(paths["/api/replay/decisions"]) == {"get", "post"}


# ---------------------------------------------------------------------------
# Events and moves
# ---------------------------------------------------------------------------
def test_events(client):
    body = client.get("/api/events").json()
    assert body["total"] >= 100 and body["cases"][:3] == ["hurricane-harvey-2017", "texas-freeze-2021-02", "distillate-shortage-2022"]
    assert sum(c["count"] for c in body["categories"]) == body["total"]
    assert body["last_week"] == max(e["replay_end"] for e in body["events"] if e["replay_end"]) == client.get("/api/regions", params={"product": "DISTILLATE"}).json()["regions"][0]["stocks"]["period"]
    starts = [e["start"] for e in body["events"] if e["start"]]
    assert starts == sorted(starts, reverse=True)
    jet = client.get("/api/events", params={"product": "JET", "region": "P5", "limit": 3}).json()
    assert 0 < len(jet["events"]) <= 3 <= jet["total"] and all("P5" in e["regions"] for e in jet["events"])
    assert client.get("/api/events", params={"text": "harvey"}).json()["events"][0]["id"] == "hurricane-harvey-2017"


def test_one_event_has_a_source_for_each_fact(client):
    body = client.get("/api/events/hurricane-harvey-2017").json()
    assert body["facts"] and body["causes"] and all(f["source"]["url"].startswith("http") and f["text"] for f in [*body["facts"], *body["causes"]])


def test_moves(client):
    body = client.get("/api/events/moves", params={"limit": 200}).json()
    assert body["total"] >= 40 and {m["kind"] for m in body["moves"]} == {"stocks", "price"} and "hindsight" in body["note"]
    m = client.get("/api/events/moves", params={"product": "GASOLINE", "region": "P1C", "kind": "stocks"}).json()["moves"][0]
    assert m["id"].startswith("move:GASOLINE.P1C.stocks:") and m["ref"] and m["base"] < m["week"] and m["replay_start"] < m["base"]
    found = client.get(f"/api/autopsy/{m['id']}")
    assert found.status_code == 200 and found.json()["kind"] == "stocks" and found.json()["region"] == "P1C"


def test_an_earlier_view_hides_later_events(client):
    body = client.get("/api/events", params={"as_of": "2017-09-06"}).json()
    assert all((e["first_public"] or "") <= "2017-09-06" and e["end"] is None and e["summary"] is None for e in body["events"])
    assert "Hurricane Harvey" not in json.dumps(body)
    assert client.get("/api/events/hurricane-harvey-2017", params={"as_of": "2017-08-01"}).status_code == 404


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------
def test_two_years_of_frames(client):
    ask = lambda **kw: client.get("/api/replay/frames", params={"product": "DISTILLATE", **kw})
    first = ask()
    body = first.json()
    assert first.status_code == 200 and len(first.content) < 300_000 and len(body["dates"]) == 105 and body["mode"] == "blind"
    began = time.process_time()
    assert ask().content == first.content
    assert time.process_time() - began < 0.25                                        # kept as ready-made JSON
    n = len(body["dates"])
    for part in ("stocks", "totals", "utilization", "lines", "prices", "tightness"):
        assert body[part] and all(len(row["values"]) == n for row in body[part]), part
    assert all(len(row["values"]) == len(body["months"]) for row in (*body["balances"], *body["movements"]))
    assert all(p["days"] == [] for p in ask(mode="research").json()["prices"])


@pytest.mark.parametrize("params, status", [({"product": "NOPE"}, 404), ({"start": "1999-01-01"}, 422), ({"start": "2010-01-01"}, 422), ({"mode": "magic"}, 422),
                                            ({"start": "soon"}, 422), ({"product": "RENEWABLE_DIESEL"}, 404)])
def test_wrong_frames(client, params, status):
    answer = client.get("/api/replay/frames", params={"product": "GASOLINE", **params})
    assert answer.status_code == status and answer.json()


# ---------------------------------------------------------------------------
# Decision log
# ---------------------------------------------------------------------------
def test_record_then_reveal(client, own_log):
    start = client.get("/api/replay/decisions", params={"product": "GASOLINE", "region": "P3"}).json()
    assert start["decisions"] == [] and "stocks" in [c["id"] for c in start["choices"]] and start["score"]["share_right"] is None
    ask = {"product": "GASOLINE", "region": "P3", "measure": "stocks", "week": "2017-08-25", "weeks_ahead": 4, "direction": "down", "change": -5, "confidence": 70}
    made = client.post("/api/replay/decisions", json=ask)
    assert made.status_code == 200 and made.json()["outcome"] is None and own_log.exists()
    assert client.get("/api/replay/decisions", params={"product": "GASOLINE", "region": "P3"}).json()["decisions"][0]["outcome"] is None
    shown = client.post(f"/api/replay/decisions/{made.json()['id']}/reveal").json()
    assert shown["outcome"]["direction"] == "down" and shown["outcome"]["right"] and shown["outcome"]["ref"]
    assert client.get("/api/replay/decisions", params={"product": "GASOLINE", "region": "P3"}).json()["score"]["share_right"] == 100


@pytest.mark.parametrize("change, status", [({"weeks_ahead": 3}, 422), ({"direction": "sideways"}, 422), ({"measure": "exports"}, 422), ({"product": "NOPE"}, 404),
                                            ({"confidence": 200}, 422), ({"week": "2090-01-01"}, 422)])
def test_wrong_decisions(client, own_log, change, status):
    ask = {"product": "GASOLINE", "region": "P3", "measure": "stocks", "week": "2017-08-25", "weeks_ahead": 4, "direction": "down", **change}
    assert client.post("/api/replay/decisions", json=ask).status_code == status and not own_log.exists()
    assert client.post("/api/replay/decisions/nothing/reveal").status_code == 404
    unknown = client.get("/api/replay/decisions", params={"product": "GASOLINE", "region": "MARS"})
    assert unknown.status_code == 404 and "Unknown region" in unknown.json()["error"]


# ---------------------------------------------------------------------------
# Autopsy
# ---------------------------------------------------------------------------
def test_autopsies_of_the_three_cases(client):
    for id in ("hurricane-harvey-2017", "texas-freeze-2021-02", "distillate-shortage-2022"):
        answer = client.get(f"/api/autopsy/{id}")
        body = answer.json()
        assert answer.status_code == 200 and len(answer.content) < 300_000 and len(body["steps"]) == 10 and body["headline"] and body["timeline"]
        refs = [p["ref"] for s in body["steps"] for p in s["data"] if p["ref"]]
        assert refs and client.get("/api/lineage", params={"ref": refs[0]}).status_code == 200
    assert client.get("/api/autopsy/hurricane-harvey-2017", params={"product": "CRUDE", "region": "US"}).json()["product"] == "CRUDE"


@pytest.mark.parametrize("path, status", [("nothing", 404), ("st-paul-park-sale-2026", 422), ("move:DISTILLATE.P9.stocks:2022-05-27", 404),
                                          ("hurricane-harvey-2017?product=ETHANOL", 422), ("hurricane-harvey-2017?as_of=2017-08-01", 404)])
def test_wrong_autopsies(client, path, status):
    answer = client.get(f"/api/autopsy/{path}")
    assert answer.status_code == status and answer.json()


@pytest.mark.parametrize("choice, says", [({"product": "ETHANOL"}, "gasoline, distillate, jet"), ({"product": "JET", "region": "P1A"}, "the East Coast (PADD 1), ")])
def test_a_refusal_offers_choices_by_name_and_not_by_code(client, choice, says):
    text = client.get("/api/autopsy/hurricane-harvey-2017", params=choice).json()["error"]
    assert says in text and not re.search(r"[A-Z]{5,}|\bP\d", text), text


# ---------------------------------------------------------------------------
# The small reference set, when nothing could be downloaded
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def small(tmp_path_factory) -> Repo:
    """The figures that came with the project: six weeks of stocks, built in a folder of their own."""
    folder, real = tmp_path_factory.mktemp("small"), get_settings()
    (folder / "reference").mkdir()
    for name in (FILE, "eia_series_map.csv"):
        shutil.copy(real.reference_dir / name, folder / "reference")
    settings = replace(real, data_dir=folder)
    return Repo(CuratedStore(settings), build_reference_set(settings))


@pytest.fixture
def offline(client, small):
    client.app.dependency_overrides[repo_at] = lambda: small
    yield client
    client.app.dependency_overrides.clear()


@pytest.mark.parametrize("path", ["events/moves", "replay/frames?product=DISTILLATE", "replay/frames?product=CRUDE&mode=research", "autopsy/hurricane-harvey-2017",
                                  "autopsy/move:DISTILLATE.P1.stocks:2026-12-18"])
def test_the_small_reference_set_is_no_history(offline, path):
    """The answer names the reason and the remedy. It does not say that EIA has no such figures."""
    answer = offline.get(f"/api/{path}")
    text = answer.json()["error"]
    assert answer.status_code == 404 and "small reference set, September to December 2026" in text and "refresh.ps1" in text and "EIA" not in text


def test_the_event_library_and_the_log_need_no_download(offline, own_log):
    assert offline.get("/api/events").json()["total"] >= 100 and offline.get("/api/events/hurricane-harvey-2017").status_code == 200
    assert offline.get("/api/replay/decisions", params={"product": "DISTILLATE", "region": "P1"}).json()["decisions"] == []
    ask = {"product": "DISTILLATE", "region": "P1", "measure": "stocks", "week": "2026-11-13", "weeks_ahead": 4, "direction": "up"}
    refused = offline.post("/api/replay/decisions", json=ask)
    assert refused.status_code == 404 and "small reference set" in refused.json()["error"] and not own_log.exists()
