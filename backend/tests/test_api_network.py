"""The network and marginal-barrel endpoints, through the real application and the real dataset."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from barrel.analytics.price_import import UserPrices, parse
from barrel.api.main import create_app
from barrel.api.routers import network as R
from barrel.assistant.endpoints import read as inside

pytestmark = pytest.mark.data
CSV = "date,series,value,unit\n2026-12-21,Rotterdam ULSD,310.0,c/gal\n2026-12-22,Rotterdam ULSD,311.0,c/gal\n"


@pytest.fixture(scope="module")
def client(tmp_path_factory) -> TestClient:
    """The application, with imported prices kept in a temporary folder."""
    app, folder = create_app(), tmp_path_factory.mktemp("user") / "prices"
    UserPrices(folder).save(parse(CSV))
    app.dependency_overrides[R.own_prices] = lambda: UserPrices(folder)
    return TestClient(app)


def read(r) -> dict:
    """The body of a good answer. ``NaN`` and ``Infinity`` are not JSON, and a browser refuses them."""
    assert r.status_code == 200, r.text[:500]

    def refuse(name: str):
        raise AssertionError(f"{name} in the answer")

    return json.loads(r.text, parse_constant=refuse)


def get(client, path: str, **params) -> dict:
    return read(client.get(f"/api{path}", params=params))


def post(client, path: str, body: dict | None = None, **params) -> dict:
    return read(client.post(f"/api{path}", json=body or {}, params=params))


def refused(client, path: str, body: dict, status: int, *words: str) -> str:
    r = client.post(f"/api{path}", json=body)
    assert r.status_code == status, r.text[:300]
    message = r.json()["error"]
    assert all(w in message for w in words), message
    return message


def test_the_router_loads_and_its_names_are_unique(client):
    assert "network" not in client.app.state.failed_routers
    schema = client.get("/api/openapi.json").json()
    assert {p for p in schema["paths"] if p.startswith(("/api/network", "/api/marginal"))} == {"/api/network/assumptions", "/api/network/optimize", "/api/marginal/options", "/api/marginal/run"}
    assert "post" in schema["paths"]["/api/network/optimize"] and "post" in schema["paths"]["/api/marginal/run"]
    assert not [name for name in schema["components"]["schemas"] if "routers__network" in name]


@pytest.mark.parametrize("as_of", [None, "2024-06-15", "2019-03-01"])
def test_every_endpoint_answers_now_and_in_the_past(client, as_of):
    when = {"as_of": as_of} if as_of else {}
    assumptions, network = get(client, "/network/assumptions", product="GASOLINE", **when), post(client, "/network/optimize", {"product": "GASOLINE"}, **when)
    assert assumptions["period"] == network["period"] and network["verified"] and {f["id"] for f in assumptions["flows"]} == {f["id"] for f in network["flows"]}
    options, run = get(client, "/marginal/options", **when), post(client, "/marginal/run", **when)
    assert run["options"] and run["destination"]["id"] in {d["id"] for d in options["destinations"]} and run["grade"]["id"] == options["defaults"]["grade"]
    if as_of:
        assert network["period"] < as_of and run["prices_as_of"] <= as_of and run["order_date"] == as_of
        assert any("nobody had them" in n for n in network["notes"]) and any("nobody had them" in n for n in run["notes"])


@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE", "ULSD", "JET"])
def test_the_network_covers_each_product_it_promises(client, product):
    a = post(client, "/network/optimize", {"product": product, "month": "2026-06"})
    assert a["product"] == product and a["period"] == "2026-06-30" and a["days"] == 30 and a["verified"]
    assert a["solve_ms"] > 0 and a["totals"]["saving"]["value"] >= 0 and len(a["regions"]) == 5                             # test_network_lp.py checks the speed
    assert all(f["origin"]["lat"] is not None and f["destination"]["lon"] is not None for f in a["flows"])                 # the map can draw each one
    cited = {i for f in a["flows"] for x in f["lines"] for i in x["source_ids"]}
    assert cited <= {s["id"] for s in a["sources"]}


def test_every_setting_reaches_the_model(client):
    base = post(client, "/network/optimize")
    flow = lambda a, id_: next(f for f in a["flows"] if f["id"] == id_)
    pipe = "P3>P1:pipeline"
    edited = post(client, "/network/optimize", {"edits": [{"id": pipe, "cost": 9.5, "limit": 650, "minimum": 610}]})
    assert (flow(edited, pipe)["cost"]["value"], flow(edited, pipe)["limit"]["value"], flow(edited, pipe)["minimum"]["value"]) == (9.5, 650, 610)
    assert flow(edited, pipe)["limit_basis"] == "yours" and flow(edited, pipe)["cost"]["data_class"] == "SCENARIO" and flow(edited, pipe)["cost_mid"] == flow(base, pipe)["cost_mid"]
    assert post(client, "/network/optimize", {"cost_case": "low"})["totals"]["actual"]["value"] < base["totals"]["actual"]["value"]
    assert post(client, "/network/optimize", {"keep_two_way": False})["totals"]["optimised"]["value"] < base["totals"]["optimised"]["value"]
    assert post(client, "/network/optimize", {"committed_pct": 100})["totals"]["saving"]["value"] == pytest.approx(0, abs=1e-6)
    more = post(client, "/network/optimize", {"demand": [{"region": "P1", "change_kbd": 50}]})
    assert next(r for r in more["regions"] if r["id"] == "P1")["demand_added"]["value"] == 50 and more["totals"]["demand_cost"]["value"] > 0
    priced = post(client, "/network/optimize", {"prices": [{"place": "TR:Eastern Canada", "value": 300.0, "unit": "c/gal"}, {"place": "P4", "value": 90}], "fuel_credits": 3.5})
    start = {x["id"]: x for x in priced["prices"]}
    assert start["TR:Eastern Canada"]["price"]["value"] == pytest.approx(126.0) and start["P4"]["basis"] == "Your figure" and priced["fuel_credits"]["value"] == 3.5
    assert {x["basis"] for x in base["prices"]} == {"Public source", "Hypothetical example"} and base["fuel_credits"]["basis"] == "Hypothetical example"
    canada = flow(priced, "TR:Eastern Canada>P1")
    assert canada["cost"]["value"] == pytest.approx(canada["trip_cost"] + 3.5 + 126.0 - start["P3"]["price"]["value"]) and canada["trip_cost"] == pytest.approx(flow(base, "TR:Eastern Canada>P1")["trip_cost"])
    costs = post(client, "/network/optimize", {"stocks_cost": 31, "exports_cost": 32, "output_cost": 33, "unmet_cost": 200})
    assert [x["cost"]["value"] for x in costs["levers"]] == [31, 32, 33, 200] and all(x["cost"]["note"] == "Your figure." for x in costs["levers"])


@pytest.mark.parametrize("path, body, status, words", [
    ("/network/optimize", {"product": "MILK"}, 404, ["Unknown product"]),
    ("/network/optimize", {"product": "CRUDE"}, 422, ["covers gasoline, distillate, ULSD and jet fuel"]),
    ("/network/optimize", {"month": "June"}, 422, ["Write the month as YYYY-MM"]),
    ("/network/optimize", {"month": "0001-01"}, 422, ["Write the month as YYYY-MM"]),
    ("/network/optimize", {"edits": [{"id": "imports>P1", "cost": 1}]}, 422, ["only a limit"]),
    ("/network/optimize", {"product": "ULSD", "month": "2005-01"}, 404, ["Choose a later month"]),
    ("/network/optimize", {"product": "ULSD", "month": "1999-01"}, 404, ["The data covers"]),
    ("/network/optimize", {"edits": [{"id": "P9>P1:pipeline", "cost": 1}]}, 404, ["no movement called"]),
    ("/network/optimize", {"demand": [{"region": "P1", "change_kbd": 1e9}]}, 422, ["larger than all the demand"]),
    ("/network/optimize", {"demand": [{"region": "P1", "change_kbd": 10}, {"region": "P1", "change_kbd": 20}]}, 422, ["once"]),
    ("/network/optimize", {"surprise": 1}, 422, ["surprise"]),
    ("/marginal/run", {"destination": "atlantis"}, 404, ["Unknown destination"]),
    ("/marginal/run", {"grade": "AVGAS"}, 404, ["Unknown grade"]),
    ("/marginal/run", {"volume_kb": -5}, 422, ["above zero"]),
    ("/marginal/run", {"order_date": "1900-01-01"}, 422, ["1 January 1900", "before the last published prices"]),
    ("/marginal/run", {"order_date": "2027-01-10", "needed_by": "2027-01-01"}, 422, ["before the order date"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam"}]}, 422, ["Enter a price"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "price_id": "user:none"}]}, 404, ["no imported series"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "price_id": "BRENT_MOON"}]}, 404, ["no price called"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "price_id": "WTI"}]}, 422, ["WTI crude, Cushing is not a price for ULSD"]),
    ("/marginal/run", {"grade": "JET", "prices": [{"place": "rotterdam", "price_id": "GASOLINE_USGC"}]}, 422, ["is not a price for jet fuel"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "value": 3.1}]}, 422, ["wrong unit"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "value": 310}]}, 200, []),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "example": True}]}, 200, []),
    ("/network/optimize", {"prices": [{"place": "TR:Atlantis", "value": 100}]}, 404, ["Unknown place"]),
    ("/network/optimize", {"prices": [{"place": "P1", "value": 310, "unit": "$/gal"}]}, 422, ["wrong unit"]),
    ("/network/optimize", {"fuel_credits": -1}, 422, ["fuel credits"]),
    ("/marginal/run", {"prices": [{"place": "rotterdam", "value": 310, "unit": "$/gal"}]}, 422, ["wrong unit"]),
    ("/marginal/run", {"edits": [{"option": "nothing", "line": "transport", "value": 1}]}, 404, ["not in this list"]),
])
def test_a_bad_request_gets_a_plain_answer(client, path, body, status, words):
    if status == 200:
        post(client, path, body)
    else:
        refused(client, path, body, status, *words)


def test_a_price_means_the_same_in_every_unit(client):
    landed = []
    for value, unit in ((130.2, "$/bbl"), (3.10, "$/gal"), (310.0, "c/gal")):
        a = post(client, "/marginal/run", {"prices": [{"place": "rotterdam", "value": value, "unit": unit}]})
        option = next(o for o in a["options"] if o["source_id"] == "rotterdam")
        assert option["origin_price"]["value"] == pytest.approx(130.2) and option["origin_price"]["data_class"] == "SCENARIO"
        landed.append(option["landed"]["value"])
    assert landed == pytest.approx([landed[0]] * 3)


def test_an_imported_price_can_stand_in_for_an_origin(client):
    mine = UserPrices(client.app.dependency_overrides[R.own_prices]().folder).list()[0]
    a = post(client, "/marginal/run", {"prices": [{"place": "rotterdam", "price_id": mine.id}, {"place": "tuxpan", "price_id": "ULSD_USGC"}]})
    by_place = {o["source_id"]: o for o in a["options"]}
    assert by_place["rotterdam"]["origin_price"]["value"] == pytest.approx(311.0 * 42 / 100) and by_place["rotterdam"]["origin_price"]["period"] == "2026-12-22"
    assert "Rotterdam ULSD" in by_place["rotterdam"]["lines"][0]["how"]
    assert by_place["tuxpan"]["origin_price"]["value"] == pytest.approx(by_place["houston"]["origin_price"]["value"]) and by_place["tuxpan"]["origin_price"]["data_class"] == "SCENARIO"
    earlier = client.post("/api/marginal/run", json={"prices": [{"place": "rotterdam", "price_id": mine.id}]}, params={"as_of": "2026-12-01"})
    assert earlier.status_code == 422 and "no value on or before" in earlier.json()["error"]


def test_modes_waits_and_volume_reach_the_answer(client):
    ships = post(client, "/marginal/run", {"modes": ["marine"], "waits": [{"mode": "marine", "days": 1}], "volume_kb": 600, "window_days": 60})
    everything = ships["options"] + ships["needs_price"]
    assert everything and {o["mode"] for o in everything} == {"marine"} and all(o["timing"]["lead_days"] == 1 for o in everything)
    assert ships["volume_kb"] == 600 and ships["rate_kbd"] == 10


def test_the_assistant_gets_the_fields_of_every_answer(repo):
    """It asks the endpoints inside the process. They answer with text that is ready to send, so its reader has to turn that back into the model."""
    asked = lambda path, body=None, **query: inside(repo, "network", path, body=body, **query).data
    run = asked("/marginal/run", {})
    assert isinstance(run, R.MarginalResult) and run.destination.name and run.options[0].landed.value > run.options[0].origin_price.value and len(run.limitations) > 1
    network = asked("/network/optimize", {})
    assert isinstance(network, R.NetworkResult) and network.verified and {r.id for r in network.regions} == {"P1", "P2", "P3", "P4", "P5"}
    assert network.shadow_note and all(b.worth.value is not None for b in network.binding if b.kind in {"limit", "together"})
    assert isinstance(asked("/network/assumptions", product="JET"), R.NetworkAssumptions) and isinstance(asked("/marginal/options"), R.MarginalCatalogue)


def test_the_solver_loads_once_the_first_supply_answer_is_ready(client, monkeypatch):
    order, real = [], R.G.run
    monkeypatch.setattr(R.G, "run", lambda *a: order.append("answer") or real(*a))
    monkeypatch.setattr(R.M, "prepare_solver", lambda: order.append("solver"))
    post(client, "/marginal/run", {"volume_kb": 137})
    assert order == ["answer", "solver"]


def test_a_repeated_question_is_answered_at_once(client):
    asks = (lambda: client.get("/api/network/assumptions"), lambda: client.post("/api/network/optimize", json={}), lambda: client.get("/api/marginal/options"), lambda: client.post("/api/marginal/run", json={}))
    for ask in asks:
        assert ask().status_code == 200
        best = min(_seconds(ask) for _ in range(5))
        assert best < 0.1, best


def _seconds(ask) -> float:
    """Processor time. Clock time would also count the wait for other programs on a busy computer."""
    start = time.process_time()
    ask()
    return time.process_time() - start
