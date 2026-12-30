"""What the refinery screen and the map need beyond the module's own tests: reported events in the list, and a status that never comes from EIA's yearly label."""

from __future__ import annotations

import re

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import events
from barrel.api.main import create_app

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def get(client: TestClient, path: str, **query) -> dict:
    r = client.get(f"/api{path}", params=query)
    assert r.status_code == 200, r.text[:300]
    return r.json()


def test_no_plant_on_the_map_runs_or_stands_without_a_recent_source(client):
    """EIA calls 128 plants operating on 1 January. That is a label with a date. A status needs a report of the last 45 days."""
    plants = get(client, "/map/refineries")["refineries"]
    assert len(plants) >= 128 and {p["eia_class"] for p in plants} <= {"operating", "idle"} and all(p["capacity_date"] for p in plants)
    for p in plants:
        assert p["status"] in {"normal", "partial", "shutdown", "unknown"}, p["name"]
        if p["status"] != "unknown":
            published = pd.Timestamp(p["report"]["source"]["published"])
            assert p["report"]["source"]["url"].startswith("https://") and pd.Timestamp.now() - published <= pd.Timedelta(days=events.STATUS_DAYS + 1), p["name"]
    assert sum(p["status"] == "unknown" for p in plants) > 100, "unknown is the normal state"


def test_map_list_and_page_give_one_status(client):
    listed, shown = {r["id"]: r["status"] for r in get(client, "/refineries")["refineries"]}, {p["id"]: p for p in get(client, "/map/refineries")["refineries"]}
    assert {i: p["status"] for i, p in shown.items()} == listed
    for i in [i for i, p in shown.items() if p["report"]][:3]:
        assert get(client, f"/refineries/{i}")["status"] == shown[i]["report"]


def test_a_past_map_knows_no_later_report(client):
    """The report of a view of 2021 cannot be from 2026, so every plant is unknown there."""
    plants = get(client, "/map/refineries", as_of="2021-06-01")["refineries"]
    assert all(p["report"] is None or p["report"]["source"]["published"] <= "2021-06-01" for p in plants)


def test_the_list_brings_the_events_of_its_refineries(client):
    everything, gulf = get(client, "/refineries"), get(client, "/refineries", padd="P3")
    assert everything["events"] and everything["events_note"]
    ids = {r["id"] for r in gulf["refineries"]}
    assert gulf["events"] and all(ids & set(e["refinery_ids"]) for e in gulf["events"]) and len(gulf["events"]) < len(everything["events"])
    assert len({e["id"] for e in everything["events"]}) == len(everything["events"]), "an event at two sites is one line"
    days = [e["start"] for e in everything["events"] if e["start"]]
    assert days == sorted(days, reverse=True)
    for e in everything["events"]:
        assert len(e["names"]) == len(e["refinery_ids"]) and e["when"] and (e["fact"] is None) == (e["source"] is None), e["title"]
    # The same events as on the pages of the refineries.
    one = next(e for e in gulf["events"] if e["fact"])
    page = get(client, f"/refineries/{one['refinery_ids'][0]}")
    assert next(e for e in page["events"] if e["id"] == one["id"])["facts"][-1]["text"] == one["fact"]


def test_a_past_list_brings_only_what_was_public_then(client):
    answer = get(client, "/refineries", as_of="2022-06-01")
    assert answer["events"] and all((e["source"] is None or e["source"]["published"] is None or e["source"]["published"] <= "2022-06-01") and (e["start"] is None or e["start"] <= "2022-06-01") for e in answer["events"])


def test_an_empty_list_has_no_events(client):
    answer = get(client, "/refineries", q="no such place")
    assert answer["refineries"] == [] and answer["events"] == [] and answer["total"]["count"] == 0


@pytest.mark.parametrize("padd", ["P1", "P2", "P3", "P4", "P5"])
def test_main_product_and_eia_label_split_the_refineries_of_every_padd(client, padd):
    """Each plant stands under one main product, or under none if the model has no run for it, and under one label of EIA."""
    whole = get(client, "/refineries", padd=padd)
    for name in ("main_product", "eia_class"):
        parts = {o["id"]: get(client, "/refineries", padd=padd, **{name: o["id"]})["refineries"] for o in whole["options"][name]}
        assert all(r[name] == value and r["padd"] == padd for value, rows in parts.items() for r in rows)
        found = [r["id"] for rows in parts.values() for r in rows]
        assert sorted(found) == sorted(r["id"] for r in whole["refineries"] if r[name] is not None) and found, (padd, name)


def _texts(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for v in value.values() if isinstance(value, dict) else value:
            yield from _texts(v)


def test_texts_name_a_publisher_and_not_the_id_of_a_source(client):
    """The process file writes "source eia_tie_67807" in its notes. A reader cannot look that up."""
    closed = get(client, "/refineries/benicia-ca")
    for answer in (closed, *(get(client, "/refining/parameters", **plant) for plant in ({"region": "US"}, {"region": "P1"}, {"type": "complex"}))):
        assert not [t for t in _texts(answer) if re.search(r"\bsources? [a-z]+_|\(\W*\)", t)]
    assert "(U.S. Energy Information Administration)" in closed["closure"]["text"]
