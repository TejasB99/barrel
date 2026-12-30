"""Market hubs on the map: every price is the one on the price board, and a place without a price has none."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import market_hubs as H
from barrel.analytics import pricing as P
from barrel.api.main import create_app
from barrel.api.routers import hubs as R

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app())


def hubs(client, product="DISTILLATE", **params) -> dict[str, dict]:
    r = client.get("/api/map/hubs", params={"product": product, **params})
    assert r.status_code == 200, r.text
    return {h["id"]: h for h in r.json()["hubs"]}


def test_prices_and_gaps_are_those_of_the_price_board(client):
    board = {r["id"]: r for g in client.get("/api/prices/board").json()["groups"] for r in g["rows"]}
    spreads = {r["formula"]: r for g in client.get("/api/prices/spreads").json()["groups"] for r in g["rows"]}
    checked = 0
    for product in ("DISTILLATE", "GASOLINE", "JET", "CRUDE"):
        for hub in hubs(client, product).values():
            for p in hub["prices"]:
                row = board[p["id"]]
                assert (p["price"]["value"], p["price"]["unit"], p["price"]["period"], p["price"]["ref"]) == (row["value"], row["unit"], row["date"], row["ref"])
                assert p["change"] == pytest.approx(row["change"], abs=1e-9)
                if p["gap"]:
                    spread = spreads[p["gap"]["name"]]
                    assert (p["gap"]["difference"]["value"], p["gap"]["difference"]["unit"]) == (pytest.approx(spread["value"], rel=1e-12), spread["unit"])
                    checked += 1
    assert checked == 5                 # New York and Los Angeles against the Gulf Coast for two products, and WTI against Brent


def test_the_gap_repeats_by_hand(client):
    found = hubs(client)
    ulsd = {id_: next(p for p in found[id_]["prices"] if p["id"].startswith("ULSD")) for id_ in ("new_york_harbor", "us_gulf_coast")}
    cents = 100 * (ulsd["new_york_harbor"]["price"]["value"] - ulsd["us_gulf_coast"]["price"]["value"])
    assert ulsd["new_york_harbor"]["gap"]["difference"]["value"] == pytest.approx(cents)
    assert ulsd["us_gulf_coast"]["gap"] is None


def test_a_place_never_borrows_a_price_in_silence(client):
    found = hubs(client)
    assert found["chicago"]["prices"] == [] and "Argus" in found["chicago"]["price_basis"]
    assert found["group_3"]["prices"] == []
    assert {p["fit"] for p in found["houston"]["prices"]} == {"region"} and all(p["gap"] is None for p in found["houston"]["prices"])
    assert {p["fit"] for p in found["san_francisco"]["prices"]} == {"nearest"}
    assert list(found)[:3] == ["us_gulf_coast", "new_york_harbor", "los_angeles"]       # places with a price of their own come first


def test_hubs_follow_the_product(client):
    assert {"cushing", "midland", "patoka"} <= hubs(client, "CRUDE").keys() and "cushing" not in hubs(client)
    assert all(not h["prices"] for h in hubs(client, "RESID").values())
    assert [p["id"] for p in hubs(client, "RBOB")["los_angeles"]["prices"]] == ["GASOLINE_LA"]
    assert client.get("/api/map/hubs", params={"product": "WATER"}).status_code == 404


def test_a_past_date_shows_the_price_of_that_day(client):
    then = hubs(client, "CRUDE", at="2020-04-20")["cushing"]["prices"][0]["price"]
    assert then["period"] == "2020-04-20" and then["value"] < 0                         # the one day on which WTI cost less than nothing
    known = hubs(client, "CRUDE", as_of="2016-03-02")["cushing"]["prices"][0]["price"]
    assert known["period"] < "2016-03-02"
    assert hubs(client, at="1995-01-06")["los_angeles"]["prices"] == []                  # EIA had no price there yet


def test_places_lie_where_they_say(client):
    found = {**hubs(client), **hubs(client, "CRUDE")}
    for id_, lat, lon in (("new_york_harbor", 40.7, -74.0), ("cushing", 35.98, -96.76), ("los_angeles", 34.0, -118.4), ("chicago", 41.8, -87.7)):
        assert (found[id_]["lat"], found[id_]["lon"]) == (pytest.approx(lat, abs=0.1), pytest.approx(lon, abs=0.1))
    assert all(h["source"] and h["source_url"].startswith("https://") and h["about"].endswith(".") for h in found.values())


def test_the_public_edition_says_that_it_leaves_a_price_out(monkeypatch):
    """New York has a price that EIA shows with permission. The public edition must not say that there is none."""
    class Public:
        edition = "public"

    monkeypatch.setattr(P, "price", lambda repo, id_, unit=None: pd.Series(dtype=float))
    found = {h["id"]: h for h in H.hubs(Public(), "DISTILLATE")}
    assert all(h["prices"] == [] for h in found.values())
    assert found["new_york_harbor"]["left_out"] and found["houston"]["left_out"] and not found["chicago"]["left_out"]
    said = R._hubs.__wrapped__(Public(), "DISTILLATE").missing
    assert "Refinitiv" in said.text and said.see.url.startswith("https://www.eia.gov/")


def test_the_full_edition_leaves_nothing_out(client):
    answer = client.get("/api/map/hubs", params={"product": "DISTILLATE"}).json()
    assert answer["missing"] is None and not any(h["left_out"] for h in answer["hubs"])
