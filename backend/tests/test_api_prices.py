"""The price endpoints, through the real application and the real dataset."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import fairvalue as V
from barrel.analytics import price_import as I
from barrel.analytics import pricing as P
from barrel.analytics.price_import import UserPrices
from barrel.api.main import create_app
from barrel.api.routers import prices as R
from barrel.config import get_settings
from barrel.core.taxonomy import PADDS
from barrel.store.repo import get_repo

pytestmark = pytest.mark.data
CSV = "date,series,value,unit\n2026-12-21,NYH RBOB barge,2.29,$/gal\n2026-12-22,NYH RBOB barge,2.3150,$/gal\n"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """The application, with imported prices kept in a temporary folder."""
    app, folder = create_app(), tmp_path_factory.mktemp("user") / "prices"
    app.dependency_overrides[R.user_prices] = lambda: UserPrices(folder)
    return TestClient(app)


def get(client, path, **params):
    r = client.get(f"/api/prices{path}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def cents(value):
    return {"value": value, "unit": "c/gal"}


def rows(answer):
    return {r["id"]: r for g in answer["groups"] for r in g["rows"]}


def test_the_router_loads_and_its_names_are_unique(client):
    assert "prices" not in client.app.state.failed_routers
    schema = client.get("/api/openapi.json").json()
    paths = {p.removeprefix("/api/prices") for p in schema["paths"] if p.startswith("/api/prices")}
    assert paths == {"/board", "/spreads", "/history", "/detail", "/arbitrage", "/arbitrage/tariffs", "/import", "/imports", "/imports/{id}", "/fair-value", "/average"}
    assert not [name for name in schema["components"]["schemas"] if "routers__prices" in name]


@pytest.mark.parametrize("as_of", [None, "2022-06-15", "2016-03-02", "2012-05-01"])
def test_every_view_works_now_and_in_the_past(client, as_of):
    when = {"as_of": as_of} if as_of else {}
    board, spreads = get(client, "/board", **when), get(client, "/spreads", **when)
    assert len(rows(board)) == len(P.PRICES) and len(rows(spreads)) == len(P.SPREADS)
    for answer in (board, spreads):
        assert all(r["value"] is not None and r["season"]["value"] is not None and len(r["year"]) > 200 for r in rows(answer).values())
    if as_of:
        assert board["at"] < as_of and all(r["date"] < as_of for r in [*rows(board).values(), *rows(spreads).values()])
    for i in ("WTI", "CRACK_321_USGC_WTI"):
        d = get(client, "/detail", id=i, **when)
        assert d["history"]["values"][-1] == d["row"]["value"] and len(d["season"]["avg"]) == 52
    assert get(client, "/history", ids="WTI,ULSD_NYH_USGC", freq="W", **when)["lines"][0]["dates"][-1] <= board["at"]
    assert get(client, "/fair-value", **when)["question"]


def test_the_board_shows_published_prices_in_any_unit(client, repo):
    native, in_cents = rows(get(client, "/board")), rows(get(client, "/board", unit="c/gal"))
    for i, d in P.PRICES.items():
        s = repo.get(d.key)
        assert native[i]["value"] == pytest.approx(s.iloc[-1]) and native[i]["change"] == pytest.approx(s.iloc[-1] - s.iloc[-2])
        assert native[i]["unit"] == d.unit and native[i]["data_class"] == "REPORTED"
        assert native[i]["source"] == "EIA daily spot prices from Refinitiv", "EIA only passes these prices on"
        assert in_cents[i]["value"] == pytest.approx(native[i]["all_units"]["cents"]) and native[i]["all_units"]["bbl"] == pytest.approx(native[i]["all_units"]["gal"] * 42)
        assert in_cents[i]["percentile_5y"] == pytest.approx(native[i]["percentile_5y"], abs=0.2)
    assert get(client, "/board", unit="$/bbl")["groups"][0]["rows"][0]["unit"] == "$/bbl"


def test_every_price_links_to_its_source(client):
    row = rows(get(client, "/board"))["WTI"]
    e = client.get("/api/lineage", params={"ref": row["ref"]}).json()
    assert e["value"] == row["value"] and e["terms"][0]["source_series_id"] == "PET.RWTC.D"


def averages(client, **params):
    """The weekly and monthly averages beside the board: {table: {row: row}}."""
    return {t["id"]: {r["id"]: r for r in t["rows"]} | {"period": t["period"]} for t in get(client, "/board", **params)["context"]}


def test_gulf_coast_crude_has_monthly_averages_apart_from_the_daily_prices(client, repo):
    board, a = get(client, "/board"), averages(client)
    lls, wti = a["lease"]["LLS"], a["lease"]["WTI"]
    s = repo.get("M.price_first_purchase.LLS.P3")
    assert lls["season"]["period"] == a["lease"]["period"] == f"{s.index[-1]:%Y-%m-%d}" and lls["season"]["value"] == s.iloc[-1] and lls["season"]["data_class"] == "REPORTED"
    assert (lls["base"]["value"], lls["base"]["ref"]) == (wti["season"]["value"], wti["season"]["ref"]) and lls["over_base"]["data_class"] == "DERIVED"
    gap = s - repo.get("M.price_first_purchase.WTI.P3")
    same = gap[(gap.index.month == s.index[-1].month) & (gap.index.year < s.index[-1].year) & (gap.index.year >= s.index[-1].year - 5)]
    assert lls["over_base"]["value"] == pytest.approx(gap.iloc[-1]) and len(same) == 5 and lls["over_base"]["avg"] == pytest.approx(same.mean())
    assert wti["base"] is None and wti["over_base"] is None                      # it is the price that the others are compared with
    assert not {"LLS", "HLS", "MARS", "ANS"} & {*rows(board), *P.SPREADS}         # no daily price and no spread uses them
    assert averages(client, unit="c/gal")["lease"]["LLS"]["season"]["value"] == pytest.approx(s.iloc[-1] / 42 * 100)
    e = client.get("/api/lineage", params={"ref": lls["season"]["ref"]}).json()
    assert e["value"] == lls["season"]["value"] and e["terms"][0]["source_series_id"] == "PET.F003075773.M" and e["terms"][0]["product"] == "Light Louisiana Sweet (LLS)"
    text = " ".join([*board["limitations"], *board["not_available"]])
    assert "no daily price for Gulf Coast crude, only monthly averages" in text and "no free Gulf Coast crude" not in text


def test_the_averages_match_eia_and_wait_for_their_release(client):
    """EIA's own figures for December 2019. By its usual schedule, the report on crude at the lease came out on 2 March 2020."""
    before, after = averages(client, as_of="2020-02-28")["lease"], averages(client, as_of="2020-03-03")["lease"]
    assert before["period"] == "2019-11-30" and after["period"] == "2019-12-31"
    assert {i: r["season"]["value"] for i, r in after.items() if i != "period"} == {
        "LLS": 57.88, "HLS": 61.03, "MARS": 57.48, "WTI": 58.89, "WTS": 58.62, "WYOMING_SWEET": 54.38, "ANS": 59.08, "KERN_RIVER": 64.65, "MIDWAY_SUNSET": 61.29, "CRUDE": 58.41}
    pump = averages(client, at="2019-12-31")["premium"]
    assert pump["period"] == "2019-12-30" and [pump[i]["season"]["value"] for i in ("US", "P1", "SCA")] == [3.209, 3.070, 3.750]


def test_premium_gasoline_stands_beside_regular(client, repo):
    premium = averages(client)["premium"]
    assert set(premium) - {"period"} == {"US", *PADDS, "SCA"}
    for region, r in premium.items():
        if region != "period":
            regular = repo.get(f"W.price_retail.RETAIL_REGULAR.{region}")[premium["period"]]
            assert r["base"]["value"] == regular and r["over_base"]["value"] == pytest.approx(r["season"]["value"] - regular) and r["over_base"]["value"] > 0
            assert client.get("/api/lineage", params={"ref": r["base"]["ref"]}).json()["value"] == regular


def test_a_stream_that_eia_dropped_is_left_out(client):
    now, then = averages(client)["lease"], averages(client, as_of="2020-03-03")["lease"]
    assert "KERN_RIVER" in then and "KERN_RIVER" not in now                       # its last figure is from March 2020


def test_missing_futures_are_stated_plainly(client):
    now, then = get(client, "/board"), get(client, "/board", as_of="2022-06-15")
    assert now["futures"]["available"] is False and now["futures"]["data_class"] == "UNAVAILABLE" and "5 April 2024" in now["futures"]["text"] and now["futures"]["curve"] == []
    assert then["futures"]["available"] is True and len(then["futures"]["curve"]) == 12
    assert "from CME Group through EIA" in then["futures"]["text"]


def test_history_dates_in_the_wrong_order_are_refused(client):
    r = client.get("/api/prices/history", params={"ids": "WTI", "start": "2026-12-01", "end": "2026-11-01"})
    assert r.status_code == 422 and r.json()["error"] == "The start date is after the end date."


def test_history_can_be_limited_and_converted(client, repo):
    h = get(client, "/history", ids=["WTI", "ULSD_NYH_USGC"], unit="$/bbl", start="2026-11-02", end="2026-11-30")
    assert [x["data_class"] for x in h["lines"]] == ["REPORTED", "DERIVED"] and h["lines"][0]["dates"][0] == "2026-11-02" and h["lines"][0]["dates"][-1] == "2026-11-30"
    assert h["lines"][1]["values"][0] == pytest.approx(P.spread(repo, "ULSD_NYH_USGC", "$/bbl")["2026-11-02"], abs=1e-5)


def test_history_with_only_an_end_date_goes_back_from_that_date(client):
    line = get(client, "/history", ids="WTI", end="2015-01-01")["lines"][0]
    assert line["dates"][0] == "2009-12-31" and line["dates"][-1] == "2014-12-31"


def test_an_empty_history_says_why(client):
    early = get(client, "/history", ids=["WTI", "ULSD_NYH"], end="2001-01-01")
    assert early["lines"][1]["values"] == [] and early["notes"] == ["NYH ULSD has no prices in this period. Its first price is from 14 June 2006."]
    late = get(client, "/history", ids="WTI", start="2027-01-01")
    assert late["lines"][0]["values"] == [] and late["notes"] == ["WTI has no prices in this period. Its last price is from 22 December 2026."]


def test_spread_detail_shows_its_legs(client):
    d = get(client, "/detail", id="CRACK_532_USGC_WTI")
    price = {x["id"]: x["price"]["value"] * (42 if x["price"]["unit"] == "$/gal" else 1) for x in d["legs"]}
    assert sum(x["weight"] * price[x["id"]] for x in d["legs"]) == pytest.approx(d["row"]["value"], abs=1e-5)
    assert d["correlation"]["values"][-1] == pytest.approx(d["row"]["correlation"], abs=1e-5) and sum(d["distribution"]["share"]) == pytest.approx(100)


def test_an_early_date_shows_only_the_prices_that_existed(client):
    old = rows(get(client, "/board", as_of="1990-06-01"))
    assert {"WTI", "GASOLINE_NYH"} <= set(old) and "ULSD_NYH" not in old and "WTI_BRENT" in rows(get(client, "/spreads", as_of="1990-06-01"))
    assert client.get("/api/prices/board", params={"as_of": "1980-01-01"}).json()["error"] == "No daily prices had been published by this date."
    assert client.get("/api/prices/detail", params={"id": "ULSD_NYH", "as_of": "1990-06-01"}).status_code == 404


@pytest.mark.parametrize("at, shown", [("2022-06-30", "2022-06-30"), ("2022-07-01", "2022-07-01"), ("2022-07-02", "2022-07-01"), ("2026-12-18", "2026-12-18")])
def test_a_chosen_day_shows_the_prices_of_that_day(client, repo, at, shown):
    board, spreads = get(client, "/board", at=at), get(client, "/spreads", at=at)
    assert board["at"] == spreads["at"] == shown and rows(board)["WTI"]["value"] == pytest.approx(P.price(repo, "WTI")[shown])
    d = get(client, "/detail", id="ULSD_NYH_USGC", at=at)
    assert d["history"]["dates"][-1] == d["row"]["date"] == shown and all(x["price"]["period"] == shown for x in d["legs"])


def test_a_chosen_day_never_shows_more_than_the_point_in_time(client):
    assert get(client, "/board", at="2022-06-30", as_of="2020-04-24")["at"] == get(client, "/board", as_of="2020-04-24")["at"]


def test_fair_value_for_a_chosen_week_is_the_estimate_made_then(client):
    then, now = get(client, "/fair-value", at="2022-06-10"), get(client, "/fair-value")
    assert then["now"]["report_week"] == "2022-06-10" and then["now"]["fair"]["value"] == pytest.approx(now["history"]["fair"][now["history"]["dates"].index("2022-06-10")], abs=1e-3)


# ---------------------------------------------------------------------------
# Arbitrage
# ---------------------------------------------------------------------------
BODY = {"origin": {"series": "ULSD_USGC"}, "destination": {"series": "ULSD_NYH"}, "freight": cents(5), "tariff": cents(2), "transit_days": 16, "loss_pct": 0.2}


def ask(client, status=200, **change):
    r = client.post("/api/prices/arbitrage", json={**BODY, **change})
    assert r.status_code == status, r.text
    return r.json()


def test_a_spot_comparison_says_what_it_is_not(client):
    a = ask(client)
    assert a["executable"] is False and "It is not an arbitrage you can execute" in a["statement"] and "nobody knows yet" in a["statement"]
    assert a["headline"].startswith("Spot comparison") and "terminal fees" in a["headline"] and a["data_class"] == "SCENARIO" and a["outcome"] is None


def test_the_worksheet_agrees_in_all_three_units(client):
    a = ask(client, volume_bbl=100_000)
    value = {x["id"]: x["value"] for x in a["lines"]}
    for unit in ("bbl", "gal", "cents"):
        costs = sum(x["value"][unit] for x in a["lines"] if x["kind"] == "cost") + value["origin"][unit]
        assert value["landed"][unit] == pytest.approx(costs, abs=1e-5) and value["margin"][unit] == pytest.approx(value["destination"][unit] - value["landed"][unit], abs=1e-5)
    assert a["margin"]["bbl"] == pytest.approx(a["margin"]["gal"] * 42, abs=1e-4) == pytest.approx(a["margin"]["cents"] * 0.42, abs=1e-4)
    assert a["break_even"]["freight"]["cents"] == pytest.approx(5 + a["margin"]["cents"], abs=1e-4)
    assert a["cargo"]["margin_usd"] == pytest.approx(100_000 * a["margin"]["bbl"], abs=1)
    assert "you must sell at" in a["break_even"]["text"]
    sources = {x["id"]: x["source"] for x in a["lines"]}
    assert sources["origin"].startswith("EIA, ") and sources["terminal"] == "Not entered, so it counts as zero" and "terminal fees" in a["not_entered"] and "freight" not in a["not_entered"]


def test_freight_can_be_a_lump_sum(client):
    each, lump = ask(client, freight={"value": 2.5, "unit": "$/bbl"}), ask(client, freight={"value": 750_000, "unit": "$"}, volume_bbl=300_000)
    assert lump["margin"] == each["margin"] and next(x for x in lump["lines"] if x["id"] == "freight")["source"] == "You entered $750,000 for 300,000 barrels"
    assert "cargo size" in ask(client, 422, freight={"value": 750_000, "unit": "$"})["error"]


def test_every_line_has_a_total_for_the_cargo(client):
    a = ask(client, volume_bbl=300_000)
    total = {x["id"]: x["cargo_usd"] for x in a["lines"]}
    assert total["margin"] == a["cargo"]["margin_usd"] and total["origin"] == a["cargo"]["outlay_usd"]
    assert total["destination"] - total["landed"] == pytest.approx(total["margin"], abs=0.02) and {x["cargo_usd"] for x in ask(client)["lines"]} == {None}


def test_a_cost_in_the_wrong_unit_is_questioned(client):
    assert ask(client)["warnings"] == []
    assert ask(client, freight={"value": 5, "unit": "$/gal"})["warnings"] == ["Freight equals $210.00 a barrel, which is very high. Check the unit."]


def test_a_forward_estimate_needs_the_users_own_price(client):
    assert "BARREL has no forward prices" in ask(client, 422, basis="forward")["error"]
    a = ask(client, basis="forward", destination={"series": "ULSD_NYH", "value": 340, "unit": "c/gal"})
    line = next(x for x in a["lines"] if x["id"] == "destination")
    assert line["source"] == "You entered" and line["data_class"] == "SCENARIO" and line["value"]["cents"] == pytest.approx(340) and "only if you can sell" in a["statement"]


def test_the_risk_of_an_unsold_barrel_does_not_depend_on_the_forward_price_typed(client, repo):
    """Counted here from the raw prices: how often a barrel sold at the spot price of the day would have lost money."""
    typed = lambda price: ask(client, basis="forward", destination={"series": "ULSD_NYH", "value": price, "unit": "c/gal"})
    low, high = typed(340), typed(420)
    s = P.price(repo, "ULSD_NYH", "c/gal")
    recent = s[s.index >= s.index[-1] - pd.DateOffset(years=5)]
    lost, days = 0, 0
    for day, price in recent.items():
        later = s[s.index >= day + pd.Timedelta(days=16)]
        if len(later):
            days, lost = days + 1, lost + (s.iloc[-1] + later.iloc[0] - price < high["break_even"]["destination"]["cents"])
    for a in (low, high):
        assert a["risk"]["observations"] == days and a["risk"]["share_wiped_out"] == pytest.approx(100 * lost / days, abs=0.01)
        assert "you do not carry this risk" in a["risk"]["text"] and "If you have not, you sell at the spot price of the day." in a["risk"]["text"]
    assert ask(client)["risk"]["share_wiped_out"] == pytest.approx(100 * lost / days, abs=0.01)         # the same barrel, seen from the spot side
    assert typed(300)["risk"]["share_wiped_out"] is None and "would have left a loss" not in typed(300)["risk"]["text"]


def test_a_rare_case_is_neither_never_nor_zero_percent(client):
    share, never, wide = R._often, ask(client, freight=cents(300)), ask(client, date="2022-05-05")
    assert [share(v) for v in (0, 0.4, 1.4, 62.5, 99.6, 100)] == ["0%", "less than 1%", "1%", "62%", "more than 99%", "100%"]
    assert "the spot margin has never been above zero since" in never["history"]["text"] and never["history"]["share_positive"] == 0
    assert 0 < wide["risk"]["share_wiped_out"] < 1 and wide["risk"]["text"].endswith("It fell far enough to wipe out this margin less than 1% of the time.")


def test_a_comparison_of_different_products_says_so(client):
    a = ask(client, origin={"series": "WTI"})
    assert a["headline"].startswith("Spot comparison of two different products: ") and "not a location arbitrage" in a["warnings"][0] and "crack spreads" in a["warnings"][0]
    grades = ask(client, destination={"series": "HEATING_OIL_NYH"})
    assert grades["headline"].startswith("Spot comparison: ") and "different grades" in grades["warnings"][0]
    assert "different" not in ask(client)["headline"]


def test_the_calculator_repeats_warnings_about_the_prices_it_uses(client):
    frozen = {"origin": {"series": "GASOLINE_USGC"}, "destination": {"series": "GASOLINE_NYH"}}
    linked = [f["text"] for f in rows(get(client, "/board"))["GASOLINE_NYH"]["flags"] if f["kind"] == "linked"]
    assert linked and ask(client, **frozen)["warnings"] == linked                                       # once, although both prices carry it
    assert ask(client, **frozen, date="2026-11-20")["warnings"] == []                                   # the gap had not frozen by then
    typed = {"origin": {"series": "GASOLINE_USGC", "value": 250, "unit": "c/gal"}, "destination": {"series": "GASOLINE_NYH", "value": 260, "unit": "c/gal"}}
    assert ask(client, **typed)["warnings"] == []                                                       # these prices are the user's own
    jump = [w for w in ask(client, destination={"series": "DIESEL_LA"})["warnings"] if w.startswith("LA diesel: moved ")]
    assert len(jump) == 1 and "Check it against another source." in jump[0]


@pytest.mark.parametrize("left_out, ending", [
    ({}, "This leaves out terminal fees, because you have not entered them."), ({"terminal": cents(1), "freight": None}, "This leaves out freight, because you have not entered it."),
    ({"tariff": None}, "This leaves out pipeline tariff and terminal fees, because you have not entered them."),
])
def test_the_headline_names_what_is_left_out(client, left_out, ending):
    assert ask(client, **left_out)["headline"].endswith(ending)


def test_a_past_comparison_shows_what_happened_next_only_if_it_was_known(client, repo):
    s = P.price(repo, "ULSD_NYH", "c/gal")
    a = ask(client, date="2026-11-02")
    assert a["outcome"]["price"]["cents"] == pytest.approx(s[s.index >= "2026-11-18"].iloc[0])
    r = client.post("/api/prices/arbitrage", json={**BODY, "date": "2026-11-02"}, params={"as_of": "2026-11-10"}).json()
    assert r["outcome"] is None and r["lines"][0]["value"] == a["lines"][0]["value"]


def test_a_price_below_zero_keeps_its_sign_in_the_text(client, repo):
    below = repo.get("D.price_spot.WTI.Cushing, OK")[pd.Timestamp("2020-04-20")]
    said = f"−${-below:.2f} a barrel"
    move = {"origin": {"series": "BRENT"}, "destination": {"series": "WTI"}, "freight": {"value": 2, "unit": "$/bbl"}, "tariff": None, "transit_days": 14, "unit": "$/bbl"}
    sold = ask(client, **move, date="2020-04-06")["outcome"]
    assert below < 0 and sold["price"]["bbl"] == pytest.approx(below) and f"WTI was {said}." in sold["text"] and "a loss of" in sold["text"]
    unsold = ask(client, **{**move, "destination": {"series": "WTI", "value": 60, "unit": "$/bbl"}}, date="2020-04-20", basis="forward")
    assert f"From {said} on 20 April 2020" in unsold["risk"]["text"]


def test_a_weekend_uses_the_last_trading_day_and_nothing_later(client):
    a = ask(client, date="2026-11-01")                                       # a Sunday
    assert a["loading_date"] == "2026-10-30" and "spot prices on 30 October 2026" in a["statement"] and a["lines"][0]["source"] == "EIA, 30 October 2026"
    assert a["history"]["line"]["dates"][-1] == "2026-10-30"                 # context stops at the loading date


def test_without_costs_the_past_shows_a_gap_and_not_a_margin(client):
    sides = {"origin": {"series": "ULSD_USGC"}, "destination": {"series": "ULSD_NYH"}}
    past = lambda **costs: client.post("/api/prices/arbitrage", json=sides | costs).json()["history"]
    bare, free = past(), past(freight=cents(0))
    assert bare["text"].startswith("Before any costs, NYH ULSD was above USGC ULSD on ") and "Enter your costs" in bare["text"] and bare["line"]["name"] == "Gap before costs"
    assert free["text"].startswith("With the same costs, the spot margin was above zero on ") and free["share_positive"] == bare["share_positive"]      # a cost of zero is still a cost that was entered


def test_two_typed_prices_need_no_series(client):
    a = ask(client, origin={"value": 80, "unit": "$/bbl"}, destination={"value": 90, "unit": "$/bbl"}, freight=None, tariff=None, transit_days=None, loss_pct=None)
    assert a["margin"]["bbl"] == 10 and a["risk"] is None and a["history"] is None


def test_interest_uses_the_treasury_rate_unless_one_is_entered(client, repo):
    a, own = ask(client), ask(client, rate_pct=7, credit_margin_pct=1)
    interest = lambda x: next(line for line in x["lines"] if line["id"] == "interest")
    origin = own["lines"][0]["value"]["bbl"]
    assert interest(own)["value"]["bbl"] == pytest.approx(origin * 0.08 * 16 / 365, abs=1e-5) and own["bill_pct"] is None
    try:
        repo.table("rates")
    except FileNotFoundError:
        assert "no interest rates" in a["warnings"][0] and a["bill_pct"] is None
    else:
        assert "US Treasury 4-week bill" in interest(a)["source"] and interest(a)["value"]["bbl"] > 0
        assert f"{a['bill_pct']:.2f}% a year" in interest(a)["source"]
        assert a["bill_term"] == "4-week" and P.day(pd.Timestamp(a["bill_date"])) in interest(a)["source"] and own["bill_term"] is None and own["bill_date"] is None


@pytest.mark.parametrize("change, status, message", [
    ({"origin": {}}, 422, "Choose a price series"), ({"origin": {"series": "NOPE"}}, 404, "no price or spread"), ({"origin": {"series": "WTI_BRENT"}}, 422, "not a spread"),
    ({"date": "2030-01-01"}, 422, "latest day with both prices"), ({"date": "1980-01-02"}, 404, "USGC ULSD and NYH ULSD have no published price in the week before 2 January 1980."),
    ({"origin": {"series": "WTI"}, "date": "1995-01-31"}, 404, "NYH ULSD has no published price in the week before 31 January 1995."),
    ({"loss_pct": 50}, 422, "Losses"), ({"freight": cents(-2)}, 422, "cannot be negative"),
    ({"destination": {"series": "user:nothing"}}, 404, "no imported series"), ({"surprise": 1}, 422, "not permitted"),
])
def test_arbitrage_problems_are_explained(client, change, status, message):
    assert message in ask(client, status, **change)["error"]


def test_numbers_that_are_not_numbers_are_refused(client):
    r = client.post("/api/prices/arbitrage", content=json.dumps({**BODY, "loss_pct": float("nan")}), headers={"Content-Type": "application/json"})
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------
def test_an_import_is_checked_saved_used_and_removed(client):
    send = lambda **kw: client.post("/api/prices/import", json=kw).json()
    assert send(text=CSV, check_only=True)["saved"] is False and get(client, "/imports")["series"] == []
    bad = send(text=CSV + "12/23/2026,NYH RBOB barge,2.3,$/gal\n")
    assert bad["saved"] is False and bad["problems"][0]["line"] == 4 and get(client, "/imports")["series"] == []

    saved = send(text=CSV, file_name="prices.csv")
    assert saved["saved"] and saved["series"][0]["added"] == 2 and "never sends" in saved["message"]
    row = get(client, "/board", unit="c/gal")["imports"][0]
    assert (row["id"], row["value"], row["data_class"], row["source"]) == ("user:nyh-rbob-barge", 231.5, "REPORTED", "your file")
    assert get(client, "/board", as_of="2026-12-21")["imports"][0]["value"] == 2.29 and get(client, "/board", as_of="2020-01-02")["imports"] == []
    assert get(client, "/board", at="2026-12-21")["imports"][0]["date"] == "2026-12-21" and get(client, "/detail", id=row["id"], at="2026-12-21")["row"]["value"] == 2.29
    a = ask(client, origin={"series": "GASOLINE_USGC"}, destination={"series": row["id"]})
    assert next(x for x in a["lines"] if x["id"] == "destination")["source"] == "Your file, 22 December 2026"
    assert get(client, "/detail", id=row["id"])["season"] is None and get(client, "/history", ids=row["id"])["lines"][0]["values"] == [2.29, 2.315]

    assert client.delete("/api/prices/imports/nyh-rbob-barge").json()["series"] == []
    assert client.get("/api/prices/detail", params={"id": row["id"]}).status_code == 404


def test_a_typed_price_works_before_the_imported_history_starts(client):
    client.post("/api/prices/import", json={"text": CSV})
    a = ask(client, destination={"series": "user:nyh-rbob-barge", "value": 250, "unit": "c/gal"}, date="2020-01-15")
    assert a["lines"][-2]["value"]["cents"] == 250 and a["risk"] is None and a["history"] is None
    client.delete("/api/prices/imports/nyh-rbob-barge")


def test_a_broken_import_never_hides_the_public_prices(tmp_path):
    app = create_app()
    app.dependency_overrides[R.user_prices] = lambda: UserPrices(tmp_path)
    client = TestClient(app)
    client.post("/api/prices/import", json={"text": CSV})
    good = get(client, "/board")
    assert len(good["imports"]) == 1 and good["import_problems"] == []
    (tmp_path / "nyh-rbob-barge.csv").unlink()
    I._load.cache_clear()
    for step in ("a file is missing", "the list is damaged"):
        board = get(client, "/board")
        assert board["groups"] == good["groups"] and board["imports"] == [] and len(board["import_problems"]) == 1, step
        (tmp_path / "index.json").write_text("{", encoding="utf-8")
    assert client.get("/api/prices/imports").status_code == 422


def test_the_real_import_folder_is_the_default():
    assert R.user_prices().folder == get_settings().user_dir / "prices"


def test_another_site_cannot_import_prices(client):
    assert client.post("/api/prices/import", json={"text": CSV}, headers={"Origin": "https://example.com"}).status_code == 403


# ---------------------------------------------------------------------------
# Fair value
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def trained():
    stored = V.load(get_settings().models_dir)
    if stored is None:
        pytest.skip("The models have not been trained. Run python -m barrel.analytics.train_fairvalue.")
    return stored


def test_fair_value_states_whether_it_beats_the_last_price(client, trained):
    f = get(client, "/fair-value")
    shown = next(m for m in f["models"] if m["shown"])
    last = next(m for m in f["models"] if m["id"] == "no_change")
    if shown["test"]["mae"] >= last["test"]["mae"]:
        assert f["verdict"]["beats_no_change"] is False and "beat the last known spread" in f["verdict"]["headline"] and not f["verdict"]["headline"].startswith("The model beat")
    assert {m["id"] for m in f["models"]} == {"no_change", "past_year", "long_run", "seasonal", "ols", "ridge", "gam", "boosting"}
    assert len({m["test"]["weeks"] for m in f["models"]}) == 1 and f["data_class"] == "ESTIMATED"
    assert any("no claim about profit" in p for p in f["verdict"]["points"]) and any("not a reason to trade" in x for x in f["limitations"])
    assert {c["id"] for c in f["checks"]} == {"look_ahead", "effects", "stationarity", "autocorrelation", "collinearity", "breaks", "drift"}


def test_the_range_comes_with_the_share_it_held_in_the_test(client, trained):
    f = get(client, "/fair-value")
    now, test = f["now"], {c["level"]: c["inside"] for c in f["coverage"] if c["period"] == "test"}
    assert (now["held80"], now["held95"]) == (pytest.approx(test[80]), pytest.approx(test[95])) and now["low95"] <= now["low80"] <= now["high80"] <= now["high95"]
    share = f"{test[80]:.0f}% of the weeks"
    assert now["text"].endswith(f"In the test, that range held the spread in {share}.") and any(share in m for m in f["method"]) and any(f"{test[80]:.0f}% of the test weeks" in p for p in f["verdict"]["points"])
    old = get(client, "/fair-value", as_of="2017-05-01")["now"]
    assert old["held80"] is None and "In the test" not in old["text"]


def test_the_drivers_add_up_to_fair_value(client, trained):
    now = get(client, "/fair-value")["now"]
    assert now["average"] + sum(d["effect"] for d in now["drivers"]) == pytest.approx(now["fair"]["value"], abs=1e-4)
    assert now["gap"] == pytest.approx(now["last"]["value"] - now["fair"]["value"], abs=1e-5)


def test_a_past_date_hides_later_results_and_whole_history_checks(client, trained):
    f = get(client, "/fair-value", as_of="2021-02-20")
    assert f["now"]["report_week"] == "2021-02-12" and f["checks"] == [] and f["statistics"] is None and f["history"]["dates"][-1] == "2021-02-12"
    assert f["history"]["actual"][-1] is None
    old = get(client, "/fair-value", as_of="2017-05-01")
    assert old["verdict"]["beats_no_change"] is None and any("the settings are not" in n for n in old["notes"])
    assert get(client, "/fair-value", as_of="2011-05-01")["available"] is False


def test_models_that_miss_a_report_say_so_at_any_date(trained, tmp_path):
    """Results trained ten weeks ago must not pass for the newest report, now or on a past date after they stop."""
    from barrel.analytics.train_fairvalue import store

    weeks = trained.weeks.iloc[:-10]
    store({**trained.report, "last_week": f"{weeks.index[-1]:%Y-%m-%d}"}, weeks, tmp_path)
    app = create_app()
    app.dependency_overrides[R.models_folder] = lambda: tmp_path
    client, released = TestClient(app), trained.weeks["released_at"]
    for when, stale in (({}, True), ({"as_of": f"{released.iloc[-5]:%Y-%m-%d}"}, True), ({"as_of": f"{released.iloc[-14]:%Y-%m-%d}"}, False)):
        f = get(client, "/fair-value", **when)
        assert f["stale"] is stale and any("Run the update command" in n for n in f["notes"]) is stale, when


def test_models_say_so_when_their_data_has_changed_within_the_week(trained, tmp_path):
    """New weather can change an input after the report, and the week alone does not show it."""
    from barrel.analytics.train_fairvalue import store

    if trained.weeks.index[-1] < get_repo().latest_period("W"):
        pytest.skip("The models miss the newest report, so another rule applies.")
    today = V.fingerprint(V.usable(*V.dataset(get_repo()))[0])
    for i, (mark, stale) in enumerate(((today, False), ("another", True))):
        store({**trained.report, "data": mark}, trained.weeks, tmp_path / str(i))
        app = create_app()
        app.dependency_overrides[R.models_folder] = lambda: tmp_path / str(i)
        f = get(TestClient(app), "/fair-value")
        assert f["stale"] is stale and any("have changed since they were trained" in n for n in f["notes"]) is stale


def test_untrained_models_give_a_reason_and_a_command(tmp_path):
    app = create_app()
    app.dependency_overrides[R.models_folder] = lambda: tmp_path
    f = get(TestClient(app), "/fair-value")
    assert f["available"] is False and f["data_class"] == "UNAVAILABLE" and f["update_command"] == V.COMMAND and f["reason"].endswith(f"have not been trained yet. Run {V.COMMAND}.")


def test_answers_are_quick_the_second_time(client):
    import time

    past = "as_of=2022-06-15"                                                # a view of the past is built again for every request
    for path in ("/board", "/spreads", "/fair-value", "/detail?id=CRACK_321_USGC_WTI", f"/board?{past}", f"/spreads?{past}", f"/fair-value?{past}", f"/detail?id=CRACK_321_USGC_WTI&{past}"):
        client.get(f"/api/prices{path}")
        took = []
        for _ in range(3):
            start = time.perf_counter()
            client.get(f"/api/prices{path}")
            took.append(time.perf_counter() - start)
        assert min(took) < 0.25, path                                        # about 20 ms on an idle machine


def test_nothing_missing_is_shown_as_zero(client, repo):
    """A series with fewer than five years of history has no five-year average, rather than a zero."""
    client.post("/api/prices/import", json={"text": CSV})
    row = get(client, "/board")["imports"][0]
    assert row["average_5y"] is None and row["percentile_5y"] is None and row["season"] is None and row["volatility"] is None
    client.delete("/api/prices/imports/nyh-rbob-barge")
    assert np.isfinite(row["value"]) and pd.Timestamp(row["date"]) == pd.Timestamp("2026-12-22")


def test_a_filed_tariff_fills_the_worksheet(client):
    offered = get(client, "/arbitrage/tariffs", origin="ULSD_USGC", destination="ULSD_NYH")
    first = offered["tariffs"][0]
    assert first["fits"] and first["typical"]["bbl"] == 3.52 and first["effective"] == "2026-09-01"
    assert all(t["data_class"] == ("DERIVED" if (t["loss_charge"] or {}).get("bbl") else "REPORTED") for t in offered["tariffs"]) and first["data_class"] == "DERIVED"      # a sum is not a published figure
    assert first["sources"] and all(s["url"].startswith("http") for s in first["sources"]) and "joins these two places" in offered["note"]
    assert (first["pipeline"], first["trip"]) == ("Colonial Pipeline", "Houston, TX to Linden, NJ") and all(t["name"] == f"{t['pipeline']}, {t['trip']}" for t in offered["tariffs"])
    sides = {"origin": {"series": "ULSD_USGC"}, "destination": {"series": "ULSD_NYH"}, "route": first["route"]}
    r = client.post("/api/prices/arbitrage", json=sides).json()
    lines = {x["id"]: x for x in r["lines"]}
    assert lines["tariff"]["value"] == first["cost"] and first["cost"]["bbl"] == pytest.approx(first["typical"]["bbl"] + first["loss_charge"]["bbl"])
    assert lines["tariff"]["value"]["bbl"] == pytest.approx(3.70, abs=0.01) and lines["tariff"]["data_class"] == "DERIVED" and "Colonial" in lines["tariff"]["source"]
    assert "pipeline tariff" not in r["not_entered"] and "18.5 days" in lines["interest"]["source"]
    assert r["headline"].endswith("This leaves out terminal fees, because you have not entered them.")          # the pipeline does the whole trip
    mine = client.post("/api/prices/arbitrage", json=sides | {"tariff": {"value": 5, "unit": "$/bbl"}, "transit_days": 10}).json()      # what you type wins
    lines = {x["id"]: x for x in mine["lines"]}
    assert lines["tariff"]["value"]["bbl"] == 5 and lines["tariff"]["source"] == "You entered" and lines["interest"]["source"].endswith("for 10 days")
    assert client.post("/api/prices/arbitrage", json=sides | {"route": "no-such-trip"}).status_code == 422
    assert client.get("/api/prices/arbitrage/tariffs", params={"origin": "no-such-price"}).status_code == 422
