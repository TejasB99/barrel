"""The refinery endpoints, through the real application and the real dataset."""

from __future__ import annotations

import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.api.main import create_app
from barrel.refining import calibration as C
from barrel.refining import process as P

pytestmark = pytest.mark.data
near = lambda x, **kw: pytest.approx(x, **{"abs": 1e-6, "rel": 1e-9, **kw})

#: One of each kind: large, light, closed, idle, without a crude unit, in Alaska and Hawaii, with a public report, without a vacuum unit.
SITES = ("port-arthur-motiva-tx", "galena-park-tx", "benicia-ca", "valdez-ak", "kapolei-hi", "corpus-christi-citgo-tx", "toledo-pbf-oh")


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


def get(client, path, code=200, **params):
    r = client.get(f"/api{path}", params=params)
    assert r.status_code == code, r.text[:400]
    return r.json()


def post(client, path, code=200, params=None, **body):
    r = client.post(f"/api/refining{path}", json=body, params=params)
    assert r.status_code == code, r.text[:400]
    return r.json()


def by_id(rows):
    return {x["id"]: x for x in rows}


def every(answer):
    """Every object inside an answer."""
    if isinstance(answer, dict):
        yield answer
    for x in answer.values() if isinstance(answer, dict) else answer if isinstance(answer, list) else ():
        yield from every(x)


def test_the_routers_load(client):
    assert not {"refineries", "refining"} & {str(x) for x in client.app.state.failed_routers}
    paths = {p for p in client.get("/api/openapi.json").json()["paths"] if p.startswith(("/api/refin",))}
    assert paths == {"/api/refineries", "/api/refineries/{id}", "/api/refining/run", "/api/refining/economics", "/api/refining/compare", "/api/refining/parameters", "/api/refining/calibration"}


# ---------------------------------------------------------------------------
# Directory
# ---------------------------------------------------------------------------
def test_the_total_row_counts_what_the_filter_shows(client):
    everything = get(client, "/refineries")
    whole = everything["total"]["capacity"]["value"]
    assert whole > 17_000 and everything["total"]["share_of_us_pct"] == near(100.0) and everything["total"]["count"] == len(everything["refineries"])
    parts = [get(client, "/refineries", padd=o["id"]) for o in everything["options"]["padd"]]
    assert sum(p["total"]["capacity"]["value"] for p in parts) == near(whole) and sum(p["total"]["count"] for p in parts) == everything["total"]["count"]
    for p in parts:
        open_ones = [r for r in p["refineries"] if r["share_of_padd_pct"] is not None]
        assert sum(r["share_of_padd_pct"] for r in open_ones) == near(100.0) and p["total"]["capacity"]["value"] == near(sum(r["capacity_kbd"] for r in open_ones))


@pytest.mark.parametrize("field, pick", [
    ("state", lambda r: r["state"]), ("operator", lambda r: r["parent"]), ("kind", lambda r: r["kind"]), ("eia_class", lambda r: r["eia_class"]), ("main_product", lambda r: r["main_product"]), ("status", lambda r: r["status"])])
def test_every_choice_of_a_filter_finds_as_many_as_it_says(client, field, pick):
    options = get(client, "/refineries")["options"][field]
    assert options
    for o in options[:6]:
        found = get(client, "/refineries", **{field: o["id"]})["refineries"]
        assert len(found) == o["count"] or field == "operator" and len(found) >= o["count"], o             # a company can be operator and parent
        assert field == "operator" or {pick(r) for r in found} == {o["id"]}


def test_filters_combine_and_refuse_what_does_not_exist(client):
    found = get(client, "/refineries", unit=["FCC", "HCU"], state="TX", min_kbd=200, max_kbd=600, q="valero")["refineries"]
    assert found and all({"FCC", "HCU"} <= set(r["unit_kbd"]) and r["state"] == "TX" and 200 <= r["capacity_kbd"] <= 600 and "valero" in f"{r['name']} {r['operator']} {r['parent']}".lower() for r in found)
    assert get(client, "/refineries", q="no such place")["total"]["counted"] == 0
    for wrong in ({"padd": "P9"}, {"unit": "KETTLE"}, {"kind": "large"}, {"status": "happy"}):
        assert "has no" in get(client, "/refineries", 422, **wrong)["error"]


def test_an_estimate_is_never_shown_as_a_report(client):
    classes = {c["id"]: c["data_class"] for c in get(client, "/refineries")["columns"]}
    assert classes["capacity_kbd"] == classes["unit_kbd"] == "REPORTED" and {classes[k] for k in ("throughput_kbd", "gasoline_pct", "diesel_pct", "jet_pct", "main_product", "complexity")} == {"ESTIMATED"}
    page = get(client, "/refineries/baytown-tx")
    assert page["capacity"]["data_class"] == "REPORTED" and page["estimate"]["throughput"]["data_class"] == page["estimate"]["data_class"] == page["margin"]["cash"]["data_class"] == "ESTIMATED"
    assert "Regional average applied to this site" in page["estimate"]["throughput"]["note"] and "not for this site" in page["estimate"]["utilization"]["note"] and "points of throughput" in page["estimate"]["accuracy"]
    assert all(f["data_class"] == "REPORTED" and f["region"] == page["district"] for f in page["observed"]["figures"]) and len(page["observed"]["figures"]) >= 6


@pytest.mark.parametrize("site", SITES)
def test_a_refinery_page_holds_together(client, site):
    page = get(client, f"/refineries/{site}")
    row = by_id(get(client, "/refineries")["refineries"])[site]
    assert (page["capacity"]["value"], page["status"]["code"], page["kind"], page["complexity"]["value"]) == (row["capacity_kbd"], row["status"], row["kind"], row["complexity"])
    for u in page["units"]:
        assert u["capacity"] > 0 and (u["share_of_padd_pct"] is None or 0 < u["share_of_padd_pct"] <= 100 + 1e-9 and u["share_of_us_pct"] <= u["share_of_padd_pct"] + 1e-9)
    if page["closure"] or page["estimate"]["reason"]:
        assert page["estimate"]["throughput"] is None and page["estimate"]["products"] == [] and page["margin"] is None and page["estimate"]["reason"]
    else:
        assert row["throughput_kbd"] == near(page["estimate"]["throughput"]["value"]) and sum(p["kbd"] for p in page["estimate"]["products"]) > 0.9 * row["throughput_kbd"]
    assert page["status"]["source"] or page["status"]["label"] == "No public status report"
    assert {n["id"] for n in page["nearby"]} >= {"product_pipelines", "principal_ports", "petroleum_docks"} and all(n["source"] and n["count"] >= len(n["places"]) for n in page["nearby"])
    assert page["routes_note"] and all(r["cost_low"] <= r["cost"] <= r["cost_high"] and r["sources"] and r["miles"] <= 40 for r in page["routes"])


def test_what_an_owner_publishes_stands_beside_the_estimate(client):
    page = get(client, "/refineries/kapolei-hi")
    report = page["owner_report"]
    assert report["owner"] == "Par Pacific Holdings" and report["source"]["url"].startswith("https://www.parpacific.com/") and [y["year"] for y in report["years"]] == [2025, 2024, 2023]
    assert report["years"][0]["throughput"]["data_class"] == "REPORTED" and report["years"][0]["throughput"]["value"] == 84.1 and by_id(report["years"][0]["parts"])["fuel_oil"]["pct"] == 29.9
    assert {c["id"] for c in report["checks"]} == {"LIGHT", "MIDDLE"} and all(c["gap"] == near(c["model"] - c["reported"]) for c in report["checks"])
    assert get(client, "/refineries/baytown-tx")["owner_report"] is None and get(client, "/refineries/kapolei-hi", as_of="2026-01-15")["owner_report"] is None


def test_an_unknown_refinery_is_a_clear_error(client):
    assert "no refinery with this id" in get(client, "/refineries/atlantis", 404)["error"]


# ---------------------------------------------------------------------------
# The process model
# ---------------------------------------------------------------------------
def test_the_diagram_can_be_drawn_without_more_arithmetic(client):
    """Every line has two ends and a colour, every place says what flows through it, and nothing gets lost on the way."""
    r, colours = post(client, "/run", region="P3", running_pct={"FCC": 40}), {c["id"] for c in get(client, "/refining/parameters", region="P3")["colours"]}
    nodes, units = by_id(r["nodes"]), by_id(r["units"])
    assert len({(n["column"], n["row"]) for n in r["nodes"]}) == len(nodes) and {s["group"] for s in r["streams"]} <= colours
    for key in ("kbd", "base_kbd"):
        for n in r["nodes"]:
            into, out = (sum(s[key] for s in r["streams"] if s[end] == n["id"]) for end in ("target", "source"))
            assert n[key] == near(out if n["kind"] == "feed" else into) and (n["kind"] != "junction" or into == near(out))
        assert all(s["source"] in nodes and s["target"] in nodes and s[key] >= 0 for s in r["streams"])
    assert sum(s["kbd"] for s in r["streams"] if s["target"] == "FCC" and s["group"] != "hydrogen") == near(units["FCC"]["charge_kbd"])
    for u in r["units"]:
        assert u["exists"] and u["load_pct"] == near(100 * u["charge_kbd"] / u["capacity_kbd"]) and u["available_kbd"] == near(u["capacity_kbd"] * u["running_pct"] / 100)
    assert {u["id"] for u in r["units"] if u["bottleneck"]} == {x["id"] for x in r["limits"]} & set(units) and "FCC" in {x["id"] for x in r["limits"] if x["new"]}


def test_the_order_of_streams_and_units_never_changes(client):
    order = lambda r: ([s["id"] for s in r["streams"]], [u["id"] for u in r["units"]], [n["id"] for n in r["nodes"]], [p["id"] for p in r["products"]])
    first = order(post(client, "/run", region="P3"))
    for body in ({"region": "P3", "running_pct": {"COKER": 0}}, {"type": "topping"}, {"refinery": "kapolei-hi", "utilization_pct": 40, "shift_pct": 100}):
        assert order(post(client, "/run", **body)) == first


def test_the_balance_line_and_the_causes_add_up(client):
    r = post(client, "/run", region="P2", utilization_pct=85, crude="light_sweet", running_pct={"HCU": 0})
    b = r["balance"]
    assert b["closes"] and b["crude_kbd"] + b["other_feeds_kbd"] + b["gain_kbd"] == near(b["products_kbd"] + b["fuel_and_losses_kbd"]) and "The two sides match" in b["text"]
    for p in [*r["products"], r["total"]]:
        assert p["change_kbd"] == near(p["kbd"] - p["base_kbd"]) == near(p["from_settings_kbd"] + p["from_units_kbd"] + p["from_crude_kbd"])
    assert r["total"]["kbd"] == near(b["products_kbd"]) and r["data_class"] == "SCENARIO" and r["utilization"]["data_class"] == "SCENARIO" and r["utilization"]["value"] == near(85.0)


def test_the_usual_run_is_an_estimate_with_the_reported_rate(client):
    r = post(client, "/run", region="P3")
    assert r["data_class"] == "ESTIMATED" and all(p["change_kbd"] == 0 for p in r["products"]) and r["utilization"]["data_class"] == "REPORTED" and r["utilization"]["ref"].startswith("series:W.utilization.CRUDE.P3@")
    assert r["plant"]["capacity"]["data_class"] == "REPORTED" and r["plant"]["capacity"]["ref"].startswith("series:W.capacity_operable.CRUDE.P3@") and r["plant"]["capacity_stream_day"]["data_class"] == "DERIVED"
    assert r["crude_kbd"] == near(r["plant"]["capacity"]["value"] * r["utilization"]["value"] / 100) and r["history"]["rows"] and r["fit"]["fit"] in ("close", "fair", "poor")
    one = post(client, "/run", refinery="toledo-pbf-oh")
    assert one["utilization"]["data_class"] == "ESTIMATED" and "A regional average applied to this plant" in one["utilization"]["note"] and any("the model gives" in x for x in one["notes"]) and any("any single site" in x for x in one["notes"])


def test_a_cracker_outage_and_a_hydrocracker_outage_differ(client):
    """At the same loss of feed the first costs gasoline and the second diesel and jet. The crude cut has a line of its own."""
    lost = {}
    for u in ("FCC", "HCU"):
        r = post(client, "/run", region="P3", running_pct={u: 0})
        feed, change = by_id(r["units"])[u]["base_charge_kbd"], {p["id"]: p["from_units_kbd"] for p in r["products"]}
        lost[u] = (change["GASOLINE"] / feed, (change["DISTILLATE"] + change["JET"]) / feed)
        assert any(p["from_crude_kbd"] < 0 for p in r["products"]) and any("The table shows that effect on its own line" in x for x in r["notes"])
    assert lost["FCC"][0] < -0.7 < lost["HCU"][0] <= 0.05 and lost["HCU"][1] < lost["FCC"][1] < 0


def test_crude_limits_shift_and_gain_can_be_set_in_the_units_of_a_trader(client):
    usual = post(client, "/run", region="P2")
    r = post(client, "/run", region="P2", crude_kbd=3500, limits_kbd={"FCC": 500}, extra_gain_pct=-0.5)
    assert r["crude_kbd"] == near(3500.0) and by_id(r["units"])["FCC"]["charge_kbd"] <= 500 + 1e-6 and "your limit" in by_id(r["limits"])["FCC"]["text"] and r["balance"]["closes"]
    assert r["balance"]["gain_kbd"] / 3500 < usual["balance"]["gain_kbd"] / usual["crude_kbd"]
    diesel, gasoline = post(client, "/run", region="P2", shift_pct=100), post(client, "/run", region="P2", shift_pct=-100)
    kbd = lambda r, p: by_id(r["products"])[p]["kbd"]
    assert kbd(diesel, "DISTILLATE") > kbd(usual, "DISTILLATE") > kbd(gasoline, "DISTILLATE") and kbd(diesel, "GASOLINE") < kbd(usual, "GASOLINE") < kbd(gasoline, "GASOLINE")
    odd = post(client, "/run", region="P2", overrides={"jet_share": 60})
    assert [x["id"] for x in odd["outside"]] == ["jet_share"] and odd["outside"][0]["high"] < 60


@pytest.mark.parametrize("body, code, message", [
    ({}, 422, "Choose one plant"), ({"region": "P3", "type": "simple"}, 422, "Choose one plant"), ({"refinery": "atlantis"}, 404, "no refinery with this id"), ({"region": "P9"}, 404, "no averages for the region P9"),
    ({"region": "P3", "utilization_pct": 130}, 422, "at most 120%"), ({"region": "P3", "utilization_pct": 90, "crude_kbd": 100}, 422, "not both"), ({"region": "P3", "crude_kbd": 99_999}, 422, "at most 120%"),
    ({"region": "P3", "running_pct": {"KETTLE": 0}}, 422, "no unit called KETTLE"), ({"region": "P3", "running_pct": {"FCC": 120}}, 422, "between 0% and 100%"), ({"type": "topping", "limits_kbd": {"FCC": 1}}, 422, "lists no catalytic cracker here"),
    ({"region": "P3", "overrides": {"alkylation.butylene.butylenes": 0}}, 422, "must be above zero"), ({"region": "P3", "overrides": {"colour": 1}}, 422, "no setting called colour"), ({"region": "P3", "crude": "tea"}, 422, "no crude called tea"), ({"refinery": "a site without a crude unit"}, 404, "no crude capacity")])
def test_a_bad_request_gets_a_sentence(client, body, code, message):
    if body.get("refinery") == "a site without a crude unit":
        body = {"refinery": get(client, "/refineries", kind="no_crude_unit")["refineries"][0]["id"]}
    said = post(client, "/run", code, **body)["error"]
    assert message in said and said.endswith(".") and "Traceback" not in said


@pytest.mark.parametrize("body", [{"region": "P3"}, {"refinery": "baytown-tx"}, {"type": "topping"}], ids=["region", "refinery", "type"])
def test_a_stopped_crude_unit_is_an_answer_and_not_a_crash(client, body):
    r = post(client, "/run", **body, running_pct={"CDU": 0})
    assert r["crude_kbd"] == 0 and r["balance"]["closes"] and r["history"] is None and all(p["pct_of_crude"] == 0 for p in r["products"]) and by_id(r["products"])["DISTILLATE"]["kbd"] < by_id(r["products"])["DISTILLATE"]["base_kbd"]
    assert any("buys 50%" in x and ("whole region" in x) == ("region" in body) for x in r["notes"])
    assert "or almost none" in post(client, "/economics", 422, **body, running_pct={"CDU": 0})["error"] and "or almost none" in post(client, "/economics", 422, **body, running_pct={"CDU": 0.5})["error"]


def test_a_region_says_how_much_of_its_run_is_not_crude(client):
    """EIA's crude input for the same week is lower than the run on this screen, and both figures stand in BARREL."""
    said = " ".join(post(client, "/run", region="P5")["notes"])
    assert "of it was not crude" in said and "of it was not crude" not in " ".join(post(client, "/run", refinery="el-segundo-ca")["notes"])


def test_a_run_is_fast_enough_for_a_slider(client):
    """Under 150 ms on this laptop. The test takes the time of the processor, because others may keep it busy."""
    for body in ({"region": "US"}, {"refinery": "baytown-tx"}):
        post(client, "/run", **body)                                # the first call builds the plant and its usual run
        start = time.process_time()
        for k in range(10):
            post(client, "/run", **body, utilization_pct=70 + k, running_pct={"FCC": 10 * k})
        assert (time.process_time() - start) / 10 < 0.15


# ---------------------------------------------------------------------------
# Economics
# ---------------------------------------------------------------------------
def test_the_margin_table_adds_up_and_names_its_prices(client):
    r = post(client, "/economics", region="P1", running_pct={"FCC": 0})
    now = {x["id"]: x["now"] for x in r["lines"]}
    assert now["cash_margin"] == near(now["product_worth"] - now["crude"] - now["transport"] - now["feeds"] - now["variable_cost"] - now["fixed_cost"]) and all(x["change"] == near(x["now"] - x["usual"]) for x in r["lines"])
    assert now["product_worth"] == near(sum(p["worth"] for p in r["products"])) and sum(p["share_of_worth_pct"] for p in r["products"]) == near(100.0)
    for p in r["prices"]:
        assert (p["kind"], p["data_class"]) in {("published", "REPORTED"), ("proxy", "ESTIMATED")} and bool(p["ref"]) == (p["kind"] == "published") and (p["reason"] or p["kind"] == "published"), p["id"]
    assert {c["id"] for c in r["costs"]} == {"transport", "gas", "power", "operating", "variable_pct", "turnaround", "credits"} and any(x["usual"] for x in r["routes"]) and all(x["sources"] for x in r["routes"])
    assert r["data_class"] == "SCENARIO" and r["proxies"]["cash_low"] <= now["cash_margin"] <= r["proxies"]["cash_high"] and r["left_out"] and r["history"]["dates"] and len(r["quality"]) == 2 and len(r["crudes"]) >= 5
    assert post(client, "/economics", region="P1")["data_class"] == "ESTIMATED"


def test_renewable_credits_stand_in_the_costs_with_their_source(client):
    """They took half of the margin in 2026. The reader must see them, where they come from, and be able to change them."""
    r = post(client, "/economics", region="P3")
    lines, cost, made = by_id(r["lines"]), by_id(r["costs"])["credits"], by_id(r["products"])
    assert lines["credits"]["sign"] == 0 and not lines["credits"]["total"] and lines["credits"]["now"] == near(cost["value"] * (made["GASOLINE"]["kbd"] + made["DISTILLATE"]["kbd"]) / r["crude_kbd"]) and lines["credits"]["now"] < lines["variable_cost"]["now"]
    assert cost["data_class"] == "ESTIMATED" and cost["source"]["publisher"] == "Valero Energy Corporation" and cost["low"] <= cost["value"] <= cost["high"] and "of renewable fuel credits" in r["headline"] and any("RINs" in x for x in r["notes"]) and not any("RINs" in x for x in r["left_out"])
    prices = by_id(r["prices"])
    assert prices["PETCHEM_NAPHTHA"]["value"] == near(0.9 * (prices["GASOLINE"]["value"] - cost["value"])) and "for fuel credits" in prices["PETCHEM_NAPHTHA"]["formula"] and "for fuel credits" not in prices["DISTILLATE"]["formula"]
    free = post(client, "/economics", region="P3", credits=0)
    assert free["data_class"] == "SCENARIO" and by_id(free["lines"])["cash_margin"]["now"] == near(lines["cash_margin"]["now"] + lines["credits"]["now"]) and by_id(free["costs"])["credits"]["data_class"] == "SCENARIO"
    then = post(client, "/economics", params={"as_of": "2025-06-15"}, region="P3")
    assert by_id(then["lines"])["credits"]["now"] == 0 and "BARREL has no figure for this date" in then["left_out"][0]


def test_the_cost_that_an_owner_publishes_is_a_reported_figure(client):
    c = by_id(post(client, "/economics", refinery="kapolei-hi")["costs"])["operating"]
    page = get(client, "/refineries/kapolei-hi")
    year = page["owner_report"]["years"][0]
    assert c["data_class"] == "REPORTED" and c["value"] == year["cost"]["value"] == 4.43 and year["margin"]["value"] == 11.69 and c["source"]["publisher"] == "Par Pacific Holdings" and "the owner reports the operating cost" in page["margin"]["note"]
    assert "publish the margin of each" in page["margin"]["note"] and "average of the region" in get(client, "/refineries/baytown-tx")["margin"]["note"]
    feeds = get(client, "/refineries/chalmette-la")["owner_report"]
    assert sum(x["pct"] for x in feeds["years"][0]["feeds"]) == 100 and "12% heavy crude" in feeds["text"] and page["owner_report"]["years"][0]["feeds"] == []
    said = [get(client, "/refineries/chalmette-la")["estimate"]["crude_note"], post(client, "/run", refinery="chalmette-la")["crude"]["note"], get(client, "/refining/parameters", refinery="chalmette-la")["usual_crude"]["note"]]
    assert all("It reports 12% heavy crude" in x and "has no source for the crude" not in x for x in said) and "has no source for the crude" in get(client, "/refineries/baytown-tx")["estimate"]["crude_note"]


@pytest.mark.parametrize("own", [{}, {"prices": {"GASOLINE": 60}}, {"yields": {"GASOLINE": 10}}, {"transport": 20}, {"days": 60}], ids=lambda x: next(iter(x), "usual"))
def test_the_share_of_past_months_can_be_counted_on_the_chart(client, own):
    r = post(client, "/economics", region="P3", **own)
    now, past = by_id(r["lines"])["gross_margin"]["now"], pd.Series(r["history"]["values"], index=pd.DatetimeIndex(r["history"]["dates"]))
    last = past[past.index >= past.index[-1] - pd.DateOffset(years=10)]
    assert len(last) == 121 and r["percentile"] == near(100 * (last < now).mean())


def test_your_own_prices_and_costs_come_back_marked(client):
    r = post(client, "/economics", region="P3", prices={"DISTILLATE": 100, "CRUDE": 70}, transport=3.5, gas=6, yields={"JET": 12})
    prices, costs = by_id(r["prices"]), by_id(r["costs"])
    assert prices["DISTILLATE"]["value"] == 100 and prices["DISTILLATE"]["kind"] == "yours" and prices["DISTILLATE"]["data_class"] == "SCENARIO" and prices["CRUDE"]["value"] == 70 and prices["GASOLINE"]["kind"] == "published"
    assert costs["transport"]["value"] == 3.5 and costs["transport"]["yours"] and not costs["power"]["yours"] and by_id(r["products"])["JET"]["pct_of_crude"] == near(12.0) and any("BARREL does not balance yours" in x for x in r["notes"])
    assert post(client, "/economics", 422, region="P3", prices={"WATER": 1})["error"].startswith("There is no price called WATER")


def test_plants_side_by_side_share_crude_rate_and_prices(client):
    r = post(client, "/compare", refinery="chalmette-la")
    assert [p["id"] for p in r["plants"]] == ["simple", "conversion", "complex", "chalmette-la"] and all(len(x["values"]) == 4 for block in ("margin", "yields", "units") for x in r[block])
    margin, yields, units = by_id(r["margin"]), by_id(r["yields"]), by_id(r["units"])
    assert margin["crude"]["values"] == near([margin["crude"]["values"][0]] * 4) and yields["GASOLINE"]["values"][0] < yields["GASOLINE"]["values"][1] < yields["GASOLINE"]["values"][2] and units["COKER"]["values"][:2] == [0.0, 0.0] and units["COKER"]["values"][2] > 0
    for k in range(4):
        assert margin["cash_margin"]["values"][k] == near(margin["contribution_margin"]["values"][k] - margin["fixed_cost"]["values"][k])
    assert "Choose at least one plant" in post(client, "/compare", 422, types=[])["error"]
    assert {p["id"]: p["capacity_kbd_class"] for p in r["plants"]} == {"simple": "ESTIMATED", "conversion": "ESTIMATED", "complex": "ESTIMATED", "chalmette-la": "REPORTED"}


def test_a_comparison_words_a_loss_as_a_loss(client):
    """In January 2010 every type of plant lost money. A sign inside an amount, such as $-2.42, is not a sentence."""
    r = post(client, "/compare", params={"as_of": "2010-01-20"})
    cash = by_id(r["margin"])["cash_margin"]["values"]
    assert max(cash) < 0 and f"loses ${-max(cash):.2f} for each barrel of crude" in r["headline"] and " less than the " in r["headline"] and "$-" not in str(r)
    assert ", ExxonMobil Baytown keeps $" in post(client, "/compare", types=[], refinery="baytown-tx")["headline"]


def test_a_comparison_says_when_a_figure_is_yours(client):
    usual, mine, average = (post(client, "/compare", **x) for x in ({}, {"prices": {"GASOLINE": 60}}, {"days": 20}))
    assert "your own figures" not in usual["headline"] and " and with your own figures, the " in mine["headline"] and mine["data_class"] == "SCENARIO" and usual["data_class"] == "ESTIMATED"
    assert average["headline"].startswith("At average prices of the 20 trading days to ") and average["data_class"] == "ESTIMATED"             # it once named one day for an average of twenty
    crude = by_id(average["margin"])["crude"]["values"][0]
    assert crude == near(by_id(post(client, "/economics", region="P3", days=20)["lines"])["crude"]["now"]) != by_id(usual["margin"])["crude"]["values"][0]             # crude is averaged over the same days as the products


# ---------------------------------------------------------------------------
# Settings and calibration
# ---------------------------------------------------------------------------
def test_every_setting_comes_with_its_source_and_can_be_sent_back(client):
    r = get(client, "/refining/parameters", region="P3")
    sources = by_id(r["sources"])
    assert len(r["parameters"]) > 150 and {p["group"] for p in r["parameters"]} == {g["id"] for g in r["groups"]} and len(r["crudes"]) == len(P.library().crudes) and [t["id"] for t in r["types"]] == list(P.TYPE_NAMES)
    for p in r["parameters"]:
        assert p["basis"] == "assumption" and (p["note"] or p["source"] in sources) or p["source"] in sources and sources[p["source"]]["url"].startswith("http"), p["id"]
    # Without the highest loads: a limit that you set yourself holds the unit back, also at the usual value.
    usual, same = post(client, "/run", region="P3"), post(client, "/run", region="P3", overrides={p["id"]: p["value"] for p in r["parameters"] if p["group"] in ("operation", "blending", "purchases", "outage") and not p["id"].startswith("most.")})
    assert {p["id"]: p["kbd"] for p in same["products"]} == near({p["id"]: p["kbd"] for p in usual["products"]}) and same["outside"] == []


def test_the_calibration_shows_every_miss(client):
    r = get(client, "/refining/calibration", region="P5")
    assert r["available"] and r["verdict"]["weak"] and {x["region"] for x in r["regions"]} == set(C.REGIONS) and {x["region"] for x in r["history"]} == {"P5"} and r["year"] == r["years"][-1] > 2025
    assert all(x["gap"] == near(x["model"] - x["eia"]) and x["role"] == C.role(x["year"]) for x in [*r["regions"], *r["history"], *r["sites"]])
    main = [x for x in r["regions"] if x["region"] in C.PADDS and x["id"] == "GASOLINE"]
    score = next(x for x in r["scores"] if x["year"] == r["year"] and x["id"] == "GASOLINE")
    assert score["model"] == near(sum(abs(x["gap"]) for x in main) / 5) and len(r["owners"]) == 12 and r["misfits"] and all(m["text"] and (m["at"] is None or m["low"] - 1e-9 <= m["at"] <= m["high"] + 1e-9) for m in r["misfits"])
    old = get(client, "/refining/calibration", year=2016)
    assert {x["year"] for x in old["regions"]} == {2016} and "The check covers" in get(client, "/refining/calibration", 404, year=1995)["error"] and get(client, "/refining/calibration", 404, region="P9")


# ---------------------------------------------------------------------------
# Across all endpoints
# ---------------------------------------------------------------------------
CALLS = [("GET", "/refineries", {}), ("GET", "/refineries/baytown-tx", {}), ("GET", "/refineries/benicia-ca", {}), ("GET", "/refining/parameters", {}), ("GET", "/refining/calibration", {}), ("POST", "/run", {"region": "P3", "running_pct": {"FCC": 0}}),
         ("POST", "/economics", {"region": "P2"}), ("POST", "/compare", {})]


def ask(client, method, path, body, as_of=None):
    params = {"as_of": as_of} if as_of else {}
    return get(client, path, **params) if method == "GET" else post(client, path, params=params, **body)


def test_every_decimal_number_has_a_class(client):
    """The rule of ``test_data_classes.py``, also on pages that it does not visit, such as one with an owner's report."""
    from test_data_classes import figures

    answers = {"/refineries": get(client, "/refineries"), **{f"/refineries/{i}": get(client, f"/refineries/{i}") for i in ("kapolei-hi", "chalmette-la", "benicia-ca")}, "/refining/calibration": get(client, "/refining/calibration"),
               "/run": post(client, "/run", refinery="toledo-pbf-oh"), "/economics": post(client, "/economics", refinery="toledo-pbf-oh"), "/compare": post(client, "/compare", refinery="toledo-pbf-oh")}
    for path, answer in answers.items():
        assert not [name for name, kind in figures(answer) if kind is None], path
    kinds = {path: dict(figures(answer)) for path, answer in answers.items()}
    page, check, run = kinds["/refineries/kapolei-hi"], kinds["/refining/calibration"], kinds["/run"]
    assert page["owner_report.years.parts.pct"] == page["owner_report.checks.reported"] == "REPORTED" and page["owner_report.checks.model"] == "ESTIMATED" and page["nearby.places.miles"] == "DERIVED"
    assert check["regions.eia"] == check["history.year_before"] == "DERIVED" and check["regions.model"] == check["regions.gap"] == "ESTIMATED" and check["owners.reported"] == "REPORTED"
    assert run["units.capacity_kbd"] == "REPORTED" and run["units.charge_kbd"] == "ESTIMATED" and run["history.rows.low_pct"] == "DERIVED"


@pytest.mark.parametrize("method, path, body", CALLS, ids=[c[1] for c in CALLS])
def test_every_number_with_a_unit_has_a_class(client, method, path, body):
    seen = 0
    for x in every(ask(client, method, path, body)):
        if "value" in x and "unit" in x and "basis" not in x and "setting" not in x and "low" not in x:
            assert x.get("data_class"), x
            seen += 1
        assert x.get("data_class", "ESTIMATED") in {"REPORTED", "DERIVED", "ESTIMATED", "SCENARIO", "UNAVAILABLE"}
    assert seen or path in ("/refining/parameters", "/refining/calibration", "/compare")


@pytest.mark.parametrize("as_of", ["2024-06-01", "2015-03-10"])
@pytest.mark.parametrize("method, path, body", CALLS, ids=[c[1] for c in CALLS])
def test_a_past_view_shows_no_later_date(client, method, path, body, as_of):
    """The list of refineries and the settings have one edition, and the answer says so. No series, price, event or week may come from later."""
    r = ask(client, method, path, body, as_of)
    later = [(k, x[k]) for x in every(r) for k in ("period", "date", "prices_date", "last_month", "start") if isinstance(x.get(k), str) and x[k][:4].isdigit() and x[k] >= as_of]
    listed = r.get("capacity_date") or (r.get("plant") or {}).get("capacity_stream_day", {}).get("period")
    assert not [x for x in later if x[1] != listed], later[:5]
    if path == "/refining/calibration":
        assert r["verdict"] is None and "cannot" not in (r["reason"] or "") and "before the months that test the model" in r["reason"] and r["owners"] == []
    if path in ("/run", "/economics", "/compare"):
        assert any("so a past view uses them too" in x for x in r["notes"])
    if path.startswith("/refineries/"):
        assert any("so a past view uses them too" in x for x in r["limitations"])


def test_the_references_open_in_the_lineage_panel(client):
    run, money, page = post(client, "/run", region="P3"), post(client, "/economics", region="P3"), get(client, "/refineries/baytown-tx")
    refs = [run["utilization"]["ref"], next(p["ref"] for p in money["prices"] if p["ref"]), next(f["ref"] for f in page["observed"]["figures"] if f["ref"])]
    for ref in refs:
        found = get(client, "/lineage", ref=ref)
        assert found and pd.Timestamp(ref.rsplit("@", 1)[1])
