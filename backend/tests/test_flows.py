"""Flows between regions, trade by country, dependency and single corridors."""

import copy
import csv
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from barrel.analytics import balances as B
from barrel.analytics import flow_data as D
from barrel.analytics import flow_routes as R
from barrel.analytics import flows as F
from barrel.analytics import seasonality as S
from barrel.analytics.lineage import explain
from barrel.api.main import create_app
from barrel.config import get_settings
from barrel.core.taxonomy import PADDS, DataClass

PRODUCTS = ("GASOLINE", "DISTILLATE", "ULSD", "JET", "CRUDE", "RESID")
MONTHS = pd.date_range("2018-01-31", "2024-06-30", freq="ME")


def monthly(value, index=MONTHS):
    return pd.Series(np.full(len(index), float(value)), index=index)


def key(component, region, partner=None, product="DISTILLATE"):
    return ("M", component, product, region, *([partner] if partner else []))


def core(**changes):
    """East Coast distillate, kb/d. The Gulf Coast supplies most of it. The balance leaves 2 kb/d unexplained."""
    p1 = {"refinery_production": 300, "imports": 100, "net_receipts": 455, "adjustments": -20, "exports": 5, "product_supplied": 828, "stock_change": 0,
          "receipts": 460, "shipments": 5, **changes}
    return {
        **{key("stocks_end", r): monthly(30) for r in ("US", *PADDS)}, **{key(c, "P1"): monthly(v) for c, v in p1.items()},
        key("receipts", "P3"): monthly(5), key("shipments", "P3"): monthly(460),
        key("move_all", "P1", "P3"): monthly(460), key("move_pipeline", "P1", "P3"): monthly(400), key("move_marine", "P1", "P3"): monthly(50),
        key("move_all", "P3", "P1"): monthly(5), key("move_all", "P1", "P2"): monthly(np.nan),
        key("move_all", "P1", "P3", "GASOLINE_FIN"): monthly(30), key("move_all", "P1", "P3", "GASOLINE_BC"): monthly(2000),
    }


def imports(**volumes):
    return {key("imports_from", "P1", name): monthly(v) for name, v in volumes.items()}


@pytest.fixture
def market(make_repo):
    """Build a dataset from ordinary series and trade series, which live in separate tables."""

    def build(series=None, trade=None):
        repo = make_repo(series or core())
        repo.__dict__["_trade"] = make_repo(trade or imports(Canada=60, Netherlands=30, Turkey=5, Turkiye=5))._core
        return repo

    return build


def by_id(rows):
    return {r["id"]: r for r in rows}


# ---------------------------------------------------------------------------
# The partner table
# ---------------------------------------------------------------------------
def test_partner_rows_are_unique_complete_and_on_the_planet():
    with open(get_settings().reference_dir / "trade_partners.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    names = [(r["partner"], region) for r in rows for region in r["us_regions"].split() or [""]]
    assert len(names) == len(set(names)) and len(rows) >= 220
    for r in rows:
        assert -180 <= float(r["lon"]) <= 180 and -60 <= float(r["lat"]) <= 75, r["partner"]
        assert r["trade_region"] in D.TRADE_REGIONS and r["basis"] in {"reference", "assumption"} and r["place"], r["partner"]
        assert r["id"] in {"PARACEL", "SPRATLY"} or (len(r["iso3"]) == 3 and len(r["iso2"]) == 2), r["partner"]
        assert r["source"].startswith("Position: ") and (r["basis"] == "assumption" or "Position: set by hand" not in r["source"]), r["partner"]
        assert r["basis"] == "reference" or r["note"], r["partner"]                             # an assumption gives its reason
    assert next(r for r in rows if r["partner"] == "Namibia")["iso2"] == "NA"                 # a country code, not a blank
    assert set(D.trade_hubs()) == set(D.TRADE_REGIONS) - {"Other"}


@pytest.mark.parametrize("name, west, south", [
    ("Brazil", True, True), ("Mexico", True, False), ("Netherlands", False, False), ("Australia", False, True), ("Korea", False, False), ("Angola", False, True),
    ("Nigeria", False, False), ("Chile", True, True), ("New Zealand", False, True), ("Saudi Arabia", False, False), ("Peru", True, True), ("Norway", False, False)])
def test_partners_sit_in_the_right_hemisphere(name, west, south):
    p = D.partner_for(name, "US")
    assert (p.lon < 0, p.lat < 0) == (west, south)


def test_canada_is_placed_by_the_region_that_trades_with_it():
    assert [D.partner_for("Canada", r).trade_region for r in ("P1", "P4", "P5", "P2", "US")] == ["Eastern Canada", "Western Canada", "Western Canada", "Canada", "Canada"]


@pytest.mark.data
def test_every_country_eia_names_is_in_the_table(repo):
    table = D.partner_table()
    assert not {i.partner for i in repo._trade.info.values() if (i.partner, i.region) not in table and (i.partner, "") not in table}


def test_an_unknown_country_is_kept_and_flagged(market):
    t = F.trade(market(trade=imports(Atlantis=100)), "DISTILLATE", "P1")
    assert t["unmapped"] == ["Atlantis"] and t["partners"][0]["lon"] is None and t["trade_regions"][0]["name"] == "Other"


# ---------------------------------------------------------------------------
# Months, averages and seasonal context
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("at, month", [(None, "2024-06-30"), ("2024-05", "2024-05-31"), ("2024-05-31", "2024-05-31"), ("2024-05-30", "2024-04-30"), ("2030-01", "2024-06-30")])
def test_an_unfinished_month_shows_the_one_before(market, at, month):
    assert D.month_of(market(), at) == pd.Timestamp(month)


@pytest.mark.parametrize("at", ["yesterday", "2024-13", "nat"])
def test_a_bad_date_is_explained(market, at):
    with pytest.raises(ValueError, match="is not a date"):
        D.month_of(market(), at)


def test_a_past_view_never_shows_an_unpublished_month(market):
    repo = market().view("2024-07-15")                       # April was the last month out: May came at the end of July
    d = F.corridor(repo, "DISTILLATE", "P3", "P1", "2024-06")
    assert d["period"] == "2024-04-30" and all(line["dates"][-1] == "2024-04-30" for line in d["history"])
    assert F.network(repo, "DISTILLATE")["period"] == F.trade(repo, "DISTILLATE", "P1")["period"] == F.dependency(repo, "DISTILLATE", "P1")["period"] == "2024-04-30"


def test_averages_are_weighted_by_days_and_skip_blanks():
    v, days = np.array([[10.0, 10.0], [20.0, np.nan]]), np.array([31.0, 28.0])
    assert D.trailing(v, days, 2)[1] == pytest.approx([(310 + 560) / 59, 10])
    assert np.isnan(D.trailing(v, days, 2)[0]).all()          # not enough months yet


def test_an_average_counts_a_blank_month_as_nothing_moved(market):
    """The Midwest sent barrels in one month of the last twelve. The average of that month alone would be twelve times too high."""
    once = monthly(np.nan)
    once.iloc[-6] = 120                                       # January 2024
    repo = market(core() | {key("move_all", "P1", "P2"): once, key("receipts", "P1"): monthly(460).add(once, fill_value=0), key("shipments", "P2"): once})
    d, year = F.network(repo, "DISTILLATE", months=12), 120 * 31 / 366
    edges, nodes = by_id(d["edges"]), by_id(d["nodes"])
    assert edges["P2>P1"]["volume"]["value"] == pytest.approx(year) and nodes["P2"]["shipments"]["value"] == pytest.approx(year)
    assert nodes["P1"]["receipts"]["value"] == pytest.approx(sum(edges[i]["volume"]["value"] for i in ("P2>P1", "P3>P1")))
    link = next(x for x in F.sankey(repo, "DISTILLATE", "P1", months=12)["links"] if x["edge"] == "P2>P1")
    assert link["volume"]["value"] == pytest.approx(year) and f"received {460 + year:.0f} kb/d" in F.network(repo, "DISTILLATE", region="P1", months=12)["headline"]
    june = by_id(F.network(repo, "DISTILLATE")["edges"])["P2>P1"]["volume"]
    assert june["value"] is None and june["data_class"] is DataClass.UNAVAILABLE             # one blank month is still "not reported"


def test_months_before_eia_collected_the_data_stay_out_of_an_average(market):
    """EIA began to report rail six months ago. Nobody knows what moved by rail before that."""
    repo = market(core() | {key("move_rail", "P1", "P3"): monthly(10, MONTHS[-6:])})
    assert by_id(F.network(repo, "DISTILLATE", scope="domestic", by_mode=True, months=12)["edges"])["P3>P1:rail"]["volume"]["value"] == pytest.approx(10)


def test_five_year_averages_count_a_blank_year_as_nothing_moved(market):
    """June had a figure in 2019, 2021 and 2023. Two empty years belong in the average as well."""
    some = monthly(np.nan)
    for i in (-61, -37, -13, -1):
        some.iloc[i] = 50
    series = core() | {key("move_all", "P1", "P2"): some, key("imports", "P1"): some, key("imports", "P3"): monthly(20), key("receipts", "P1"): monthly(460).add(some, fill_value=0)}
    repo = market(series, {key("imports_from", "P1", "Canada"): some, key("imports_from", "P3", "Mexico"): monthly(20)})
    trade, corridor = F.trade(repo, "DISTILLATE", "P1"), F.corridor(repo, "DISTILLATE", "P2", "P1")
    edges = by_id(F.network(repo, "DISTILLATE", group="country")["edges"])
    for v in (edges["P2>P1"]["volume"], edges["CAN-E>P1"]["volume"], corridor["modes"][0]["volume"], trade["total"], trade["partners"][0]["volume"], trade["trade_regions"][0]["volume"]):
        assert (v["value"], v["avg"], v["years"]) == (50, pytest.approx(30), 5) and v["deviation_pct"] == pytest.approx(100 * 20 / 30)
        assert v["previous"] is None and v["change"] is None                                  # May was blank, so there is no change on the month
    assert corridor["seasonal"]["avg"][5] == 30 and corridor["seasonal"]["previous"][4:7] == [None, 50, None]       # the lines keep their gaps
    assert corridor["share"]["avg"] == pytest.approx(np.mean([100 * v / (300 + 460 + 2 * v) for v in (50, 0, 50, 0, 50)]))


def test_a_regional_list_can_begin_years_after_the_national_one(market):
    """EIA listed exports by country for the United States from 1993 and for each region from 2010. The years between are not known, so they are not zero."""
    late = MONTHS[36:]                                        # January 2021
    series = core(exports=50) | {key("exports", "US"): monthly(50), key("imports", "US"): monthly(100)}
    trade = {key("exports_to", "US", "Chile"): monthly(50), key("exports_to", "P1", "Chile"): monthly(50, late), key("imports_from", "US", "Canada"): monthly(100),
             key("imports_from", "P1", "Canada"): monthly(80, late), key("imports_from", "P1", "Spain"): monthly(20, late)}
    repo = market(series, trade)
    june = next(r for r in F.trade(repo, "DISTILLATE", "P1", "exports")["partners"])["volume"]
    assert (june["value"], june["avg"], june["years"]) == (50, 50, 3)                          # not 30, the average with two empty years
    early = F.trade(repo, "DISTILLATE", "P1", "exports", at="2020-06")
    assert early["partners"] == [] and early["total"]["value"] == 50 and early["notes"][0] == "EIA lists distillate exports by country from January 2021 on. Before that, the countries are not known."
    assert F.trade(repo, "DISTILLATE", "P1", "exports", at="2021-06")["notes"][0] == early["notes"][0] and F.trade(repo, "DISTILLATE", "P1", "exports")["notes"] == []       # part of the year has no list
    network = F.network(repo, "DISTILLATE", at="2020-06")
    assert any("100 kb/d of imports into the East Coast, 50 kb/d of exports from the East Coast" in n for n in network["notes"])
    assert not any("no country is listed" in n for n in F.network(repo, "DISTILLATE", months=60)["notes"])     # an average covers the months with a list
    then, now = F.dependency(repo, "DISTILLATE", "P1", at="2020-06"), F.dependency(repo, "DISTILLATE", "P1")
    assert then["hhi_outside"]["value"] is None and then["notes"][0] == then["hhi_outside"]["note"] == "EIA did not list distillate imports by country at that time."
    assert then["largest"]["id"] == "P3>P1" and now["hhi_outside"]["value"] == pytest.approx(10000 * (460**2 + 80**2 + 20**2) / 560**2) and now["hhi_outside"]["years"] == 3
    past = F.dependency(repo.view("2020-09-15"), "DISTILLATE", "P1")
    assert past["hhi_outside"]["value"] is None and past["notes"][0] == "BARREL has no distillate imports by country for the East Coast."


def test_the_map_says_which_trade_it_cannot_draw(market):
    totals = core() | {key("imports", "US"): monthly(100)}
    def notes(repo, **k):
        return [n for n in F.network(repo, "DISTILLATE", **k)["notes"] if "map" in n]
    none = market(totals, {key("exports_to", "P1", "Chile"): monthly(5)})                     # no list of origins at all, as for RBOB
    assert notes(none) == ["BARREL has no distillate imports by country for the United States. This leaves 100 kb/d of imports off the map."]
    assert notes(none, region="P1") == ["BARREL has no distillate imports by country for the East Coast. This leaves 100 kb/d of imports off the map."]
    assert notes(none, scope="domestic") == notes(none, mode="pipeline", scope="domestic") == []
    national = market(totals, {key("imports_from", "US", "Canada"): monthly(100), key("exports_to", "P1", "Chile"): monthly(5)})           # origins for the whole country only, as for crude
    assert notes(national) == [] and notes(national, region="P1") == ["Some trade is missing from the map, because no country is listed for it: 100 kb/d of imports into the East Coast."]


def ending(data, last):
    """The same series as a dataset that ends in ``last``."""
    return {k: s[s.index <= last] for k, s in data.items() if (s.index <= last).any()}


def test_a_past_view_knows_nothing_of_later_months(market):
    """Later: a corridor, a mode, two countries and a second name for Turkey appear, and a list of countries comes back after a gap."""
    late, gap = MONTHS[-5:], monthly(100)
    gap.iloc[-9:-6] = np.nan                                   # October to December 2023
    canada = monthly(60).where(gap.notna())
    series = core() | {key("imports", "P1"): gap, key("move_all", "P1", "P4"): monthly(70, late), key("move_rail", "P1", "P3"): monthly(10, late)}
    trade = {key("imports_from", "P1", "Canada"): canada, key("imports_from", "P1", "Turkey"): monthly(40).where(gap.notna()), key("imports_from", "P1", "Turkiye"): monthly(5, late),
             key("imports_from", "P1", "Spain"): monthly(30, late), key("exports_to", "P1", "Chile"): monthly(5, late)}
    whole, short = market(series, trade).view("2024-03-15"), market(ending(series, MONTHS[-7]), ending(trade, MONTHS[-7])).view("2024-03-15")
    for ask in (lambda r: F.network(r, "DISTILLATE", group="country"), lambda r: F.network(r, "DISTILLATE", months=12, by_mode=True), lambda r: F.trade(r, "DISTILLATE", "P1"),
                lambda r: F.corridor(r, "DISTILLATE", "P3", "P1"), lambda r: F.corridor(r, "DISTILLATE", "Mediterranean", "P1"), lambda r: F.dependency(r, "DISTILLATE", "P1"),
                lambda r: F.sankey(r, "DISTILLATE", "P1", months=12, group="country")):
        assert ask(whole) == ask(short)
    turkey = by_id(F.trade(whole, "DISTILLATE", "P1", at="2023-09")["partners"])["TUR>P1"]
    assert turkey["keys"] == ["M.imports_from.DISTILLATE.P1.Turkey"] and turkey["volume"]["data_class"] is DataClass.REPORTED
    assert F.corridor(whole, "DISTILLATE", "Mediterranean", "P1")["countries"] == [] and [m["mode"] for m in F.corridor(whole, "DISTILLATE", "P3", "P1")["modes"]] == ["all", "pipeline", "marine", "other"]
    for origin, destination, text in (("Spain", "P1", "never reported"), ("P4", "P1", "never reported"), ("P1", "Chile", "exports by country")):
        with pytest.raises(LookupError, match=text):
            F.corridor(whole, "DISTILLATE", origin, destination)


@pytest.mark.data
def test_each_corridor_is_the_sum_of_its_published_series(repo):
    """The table reads all 1,700 series in one go. One after the other, they must give the same."""
    g = D.grid(repo, "GASOLINE")
    some = [e for i, e in enumerate(g.edges) if e.mode != "trade" or i % 25 == 0]
    for e in some:
        want, j = pd.concat([repo.get(k) for k in e.keys], axis=1).sum(axis=1, min_count=1).reindex(g.index).to_numpy(), g.column[e.id]
        assert np.array_equal(~np.isnan(want), g.listed[:, j]) and np.allclose(want[g.listed[:, j]], g.values[g.listed[:, j], j], rtol=1e-12, atol=0), e.id
        assert all(g.index[g.listed[:, j]][0] <= repo.get(k).index[0] and D.month_number(repo.get(k).index[:1])[0] == g.began[k] for k in e.keys), e.id
    assert {len(e.keys) > 1 for e in some} == {True, False} and len({e.kind for e in some}) == 4


@pytest.mark.data
@pytest.mark.parametrize("product, as_of", [("JET", "2019-06-15"), ("CRUDE", "2012-03-10"), ("GASOLINE", "2016-10-05"), ("RENEWABLE_DIESEL", "2023-08-01")])
def test_a_real_past_view_equals_a_dataset_that_ends_there(repo, product, as_of):
    view = repo.view(as_of)
    last, past = np.datetime64(view.latest_period("M"), "ns"), copy.copy(repo)
    for name in ("_core", "_trade"):
        full, table = getattr(repo, name), copy.copy(getattr(repo, name))
        dates = full.dates()
        rows = {k: int(np.searchsorted(dates[s], last, side="right")) for k, s in full.slices.items() if k[0] == "M"}
        table.slices = {k: slice(full.slices[k].start, full.slices[k].start + n) for k, n in rows.items() if n}
        table.info = {k: full.info[k] for k in table.slices}
        past.__dict__[name] = table
    seen, want = D.grid(view, product), D._build(past, product)
    assert len(seen.edges) < len(D.grid(repo, product).edges) and seen.edges == want.edges and seen.index.equals(want.index) and seen.column == want.column
    for name in ("values", "listed", "unsure", "quiet"):
        np.testing.assert_array_equal(getattr(seen, name), getattr(want, name), err_msg=name)
    for name in ("missing", "covered"):
        one, two = getattr(seen, name), getattr(want, name)
        assert one.keys() == two.keys() and all((one[k] == two[k]).all() for k in two), name


@pytest.mark.data
@pytest.mark.parametrize("product", ("CRUDE", "JET", "GASOLINE"))
def test_real_averages_agree_on_the_map_the_sankey_and_the_nodes(repo, product):
    for at, months in (("2026-09", 12), ("2023-06", 12), ("2021-02", 36)):
        d = F.network(repo, product, at, group="country", months=months)
        edges, nodes = by_id(d["edges"]), by_id(d["nodes"])
        for region in PADDS:
            for link in F.sankey(repo, product, region, at, group="country", months=months)["links"]:
                if link["edge"] and not link["edge"].endswith(">US"):
                    assert edges[link["edge"]]["volume"]["value"] == pytest.approx(link["volume"]["value"]), (at, link["edge"])
            for total, end in (("receipts", "destination"), ("shipments", "origin")):
                moved = sum(e["volume"]["value"] for e in edges.values() if e["kind"] == "domestic" and e[end] == region)
                assert moved == pytest.approx(nodes[region][total]["value"], abs=0.5), (at, region, total)


def test_context_for_all_edges_matches_the_seasonality_module():
    rng = np.random.default_rng(3)
    v = rng.normal(100, 25, (len(MONTHS), 40))
    v[rng.random(v.shape) < 0.15] = np.nan
    v[:, 0] = 50.0                                            # no spread: z-scores must be blank, not infinite
    compared = 0
    for pos in (len(MONTHS) - 1, 40, 20):
        ctx = D.context(v, pos)
        for j in np.flatnonzero(~np.isnan(v[pos])):
            want = S.snapshot(pd.Series(v[:, j], index=MONTHS), "M", MONTHS[pos])
            for k in ("value", "yoy", "avg", "min", "max", "deviation", "deviation_pct", "percentile", "z", "robust_z", "years"):
                got = None if np.isnan(ctx[k][j]) else ctx[k][j]
                assert got == (None if want[k] is None else pytest.approx(want[k], abs=1e-9)), (k, pos, j)
                compared += 1
    assert compared > 500


# ---------------------------------------------------------------------------
# The network
# ---------------------------------------------------------------------------
def test_an_edge_carries_what_a_trader_needs(market):
    d = F.network(market(), "DISTILLATE")
    e = by_id(d["edges"])["P3>P1"]
    v = e["volume"]
    assert (v["value"], v["unit"], v["data_class"], v["ref"]) == (460, "kb/d", DataClass.REPORTED, "series:M.move_all.DISTILLATE.P1.P3@2024-06-30")
    assert (v["avg"], v["years"], e["origin"], e["destination"], e["mode"]) == (460, 5, "P3", "P1", "all")
    assert e["high"]["value"] == 460 and "not a capacity" in e["high"]["note"]
    assert e["destination_share"] == pytest.approx(100 * 460 / 860)
    assert {"capacity", "transportation cost", "transit time"} <= {u["field"] for u in d["unavailable"]}
    assert all("The detail of a corridor" in u["reason"] for u in d["unavailable"] if u["field"] in ("capacity", "transportation cost", "transit time"))       # which has typical ones


def test_the_highest_month_covers_exactly_five_years(market):
    moved = monthly(460)
    moved.iloc[-61], moved.iloc[-60] = 900, 700                # June 2019 is a month too old, July 2019 is the first one inside
    e = by_id(F.network(market(core() | {key("move_all", "P1", "P3"): moved}), "DISTILLATE")["edges"])["P3>P1"]
    assert (e["high"]["value"], e["high"]["month"]) == (700, "2019-07-31") and e["high"]["share"] == pytest.approx(100 * 460 / 700)


def test_a_corridor_eia_leaves_blank_is_not_zero(market):
    repo = market()
    assert "P2>P1" not in by_id(F.network(repo, "DISTILLATE")["edges"])
    assert D.grid(repo, "DISTILLATE").series("P2>P1").isna().all()


def test_the_united_states_as_a_region_means_every_movement(market):
    whole, us = F.network(market(), "DISTILLATE"), F.network(market(), "DISTILLATE", region="US")
    assert us["edges"] == whole["edges"] and us["headline"] == whole["headline"] and us["region"] == "US"
    assert {e["id"] for e in F.network(market(), "DISTILLATE", region="P3")["edges"]} == {"P3>P1", "P1>P3"}


def test_modes_add_up_and_the_rest_is_shown(market):
    d = by_id(F.network(market(), "DISTILLATE", scope="domestic", by_mode=True)["edges"])
    assert [d[f"P3>P1:{m}"]["volume"]["value"] for m in ("pipeline", "marine", "other")] == [400, 50, 10]
    assert d["P3>P1:other"]["volume"]["data_class"] is DataClass.DERIVED
    only = F.network(market(), "DISTILLATE", mode="pipeline")
    assert [e["mode"] for e in only["edges"]] == ["pipeline"] and any("trade is hidden" in n for n in only["notes"])


def test_total_gasoline_is_finished_gasoline_plus_components(market):
    e = by_id(F.network(market(), "GASOLINE", scope="domestic")["edges"])["P3>P1"]
    assert e["volume"]["value"] == 2030 and len(e["keys"]) == 2
    assert e["volume"]["data_class"] is DataClass.DERIVED and e["volume"]["ref"] is None


def test_two_eia_names_for_one_country_are_added(market):
    countries = by_id(F.network(market(), "DISTILLATE", scope="imports", group="country")["edges"])
    assert countries["TUR>P1"]["volume"]["value"] == 10 and len(countries["TUR>P1"]["keys"]) == 2
    regions = by_id(F.network(market(), "DISTILLATE", scope="imports")["edges"])
    assert regions["TR:Eastern Canada>P1"]["volume"]["value"] == 60 and [m["id"] for m in regions["TR:Mediterranean>P1"]["members"]] == ["TUR"]


def test_a_country_missing_from_a_complete_list_had_no_trade(market):
    listed = monthly(30, MONTHS[[70, 72]])                     # November 2023 and January 2024
    repo = market(core() | {key("imports", "P1"): monthly(60).add(listed, fill_value=0)}, imports(Canada=60) | {key("imports_from", "P1", "Spain"): listed})
    g = D.grid(repo, "DISTILLATE")
    j = g.column["ESP>P1"]
    assert list(g.values[70:73, j]) == [30, 0, 30] and list(g.listed[70:73, j]) == [True, False, True]
    spain = next(r for r in F.trade(repo, "DISTILLATE", "P1")["partners"] if r["name"] == "Spain")
    assert spain["average_12"]["value"] == pytest.approx(30 * (30 + 31) / 366) and spain["months_active"] == 2 and spain["last_month"] == "2024-01-31"


def test_a_zero_that_barrel_worked_out_is_not_labelled_as_reported(market):
    """EIA never published "Spain 0". BARREL concluded it from the rest of the list, so there is no EIA figure to link to."""
    listed = monthly(30, MONTHS[:-1])
    repo = market(core() | {key("imports", "P1"): monthly(60).add(listed, fill_value=0)}, imports(Canada=60) | {key("imports_from", "P1", "Spain"): listed})
    t = F.trade(repo, "DISTILLATE", "P1")
    spain, canada = (next(r["volume"] for r in t["partners"] if r["name"] == n) for n in ("Spain", "Eastern Canada"))
    assert (spain["value"], spain["data_class"], spain["ref"]) == (0, DataClass.DERIVED, None) and "did not list this country" in spain["note"]
    assert (canada["value"], canada["data_class"], canada["note"]) == (60, DataClass.REPORTED, None) and canada["ref"]
    lines = by_id(t["history"])
    assert lines["CAN-E>P1"]["data_class"] is DataClass.REPORTED and lines["ESP>P1"]["data_class"] is DataClass.DERIVED and "no trade" in lines["ESP>P1"]["note"]
    one = F.corridor(repo, "DISTILLATE", "Spain", "P1")
    assert one["modes"][0]["volume"]["data_class"] is DataClass.DERIVED and one["modes"][0]["volume"]["ref"] is None and one["headline"].startswith("No distillate moved from Spain")
    assert F.corridor(repo, "DISTILLATE", "P3", "P1")["history"][0]["data_class"] is DataClass.REPORTED


def test_a_country_missing_from_a_short_list_is_unknown_not_zero(market):
    """EIA's total for June is 100 kb/d and the list adds up to 70, so somebody is missing from it."""
    repo = market(trade=imports(Canada=70) | {key("imports_from", "P1", "Spain"): monthly(30, MONTHS[:-1])})
    assert np.isnan(D.grid(repo, "DISTILLATE").series("ESP>P1").iloc[-1]) and D.grid(repo, "DISTILLATE").short_by("import", "P1", len(MONTHS) - 1) == 30
    t = F.trade(repo, "DISTILLATE", "P1")
    spain = next(r for r in t["partners"] if r["name"] == "Spain")
    assert spain["volume"]["value"] is None and spain["volume"]["data_class"] is DataClass.UNAVAILABLE and "not known" in spain["volume"]["note"]
    assert spain["average_12"]["value"] == pytest.approx(30 * 336 / 366)                          # what was listed, over every day of the year
    canada = next(r for r in t["partners"] if r["name"] == "Eastern Canada")
    assert canada["share"] == pytest.approx(70) and sum(r["share_12"] for r in t["partners"]) == pytest.approx(100 * (70 + 30 * 336 / 366) / 100)      # of EIA's total, not of the list
    assert t["reconciliation"]["gap_kb"] == pytest.approx(-900) and "at least one country is missing" in t["reconciliation"]["text"]
    c = F.corridor(repo, "DISTILLATE", "Spain", "P1")
    assert c["headline"].startswith("EIA did not report how much distillate moved from Spain") and any("30 kb/d short" in n for n in c["notes"])
    assert any("30 kb/d of imports into the East Coast" in n for n in F.network(repo, "DISTILLATE")["notes"])
    year = by_id(F.network(repo, "DISTILLATE", scope="imports", group="country", months=12)["edges"])["ESP>P1"]
    assert year["volume"]["value"] == pytest.approx(spain["average_12"]["value"])                 # the map and the table agree


def test_the_headline_names_a_leader_only_when_unlisted_barrels_cannot_change_it(market):
    sure = F.trade(market(trade=imports(Canada=70, Netherlands=10)), "DISTILLATE", "P1")["headline"]
    assert "the largest trade region was Eastern Canada with 70%" in sure
    unsure = F.trade(market(trade=imports(Canada=45, Netherlands=10)), "DISTILLATE", "P1")["headline"]
    assert unsure.endswith("the list of countries leaves out 45% of the trade, so the largest trade region is not known.")


@pytest.mark.parametrize("total, expected, gap", [(100, None, -3000), (0, 0, 0)])
def test_an_empty_list_is_read_together_with_the_total(market, total, expected, gap):
    """Nobody is listed for June. A total of 100 means nobody knows who. A total of 0 means there was no trade."""
    june = monthly(60)
    june.iloc[-1] = total
    repo = market(core() | {key("imports", "P1"): june}, {key("imports_from", "P1", "Canada"): monthly(60, MONTHS[:-1])})
    t = F.trade(repo, "DISTILLATE", "P1")
    assert t["partners"][0]["volume"]["value"] == expected and t["reconciliation"]["gap_kb"] == pytest.approx(gap)


@pytest.mark.data
@pytest.mark.parametrize("product", ("DISTILLATE", "CRUDE", "RENEWABLE_DIESEL"))
def test_short_lists_are_measured_against_the_published_total(repo, product):
    g = D.grid(repo, product)
    for (kind, region), gap in g.missing.items():
        js = [j for j, e in enumerate(g.edges) if (e.kind, e.region) == (kind, region)]
        listed = np.nansum(np.where(g.listed[:, js], g.values[:, js], 0.0), axis=1)
        short = repo.series("M", f"{kind}s", product, region).reindex(g.index).to_numpy() - listed
        assert gap == pytest.approx(np.where(np.nan_to_num(short) * g.days > B.TOLERANCE_KB, short, 0.0)), (kind, region)
        assert not g.unsure[gap == 0][:, js].any() and np.isnan(g.values[g.unsure]).all()


# ---------------------------------------------------------------------------
# Conservation
# ---------------------------------------------------------------------------
def test_conservation_passes_when_receipts_equal_shipments(market):
    c = D.conservation(market(), "DISTILLATE", MONTHS[-1])
    assert c["passed"] and [x["gap_kb"] for x in c["checks"]] == [0, 0, 0, 0] and "does not prove" in c["note"]


def test_conservation_finds_and_measures_a_gap(market):
    c = by_id(D.conservation(market(core(receipts=470)), "DISTILLATE", MONTHS[-1])["checks"])
    assert not any(c[i]["passed"] for i in ("national", "receipts", "net")) and c["shipments"]["passed"]
    assert c["receipts"]["gap_kb"] == pytest.approx(10 * 30) and c["receipts"]["gap_region"] == "East Coast"       # 10 kb/d for 30 days


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_five_years_of_real_movements_conserve_barrels(repo, product):
    c = D.conservation(repo, product, repo.latest_period("M"))
    assert c["passed"] and len(c["checks"]) == 4
    assert all(x["months_checked"] == 60 and x["largest_kb"] <= B.TOLERANCE_KB for x in c["checks"]), c["checks"]


# ---------------------------------------------------------------------------
# The Sankey
# ---------------------------------------------------------------------------
def flows_at(d, node):
    into = sum(x["volume"]["value"] for x in d["links"] if x["target"] == node)
    return into, sum(x["volume"]["value"] for x in d["links"] if x["source"] == node)


def test_sankey_shows_every_line_and_the_rounding(market):
    d = F.sankey(market(), "DISTILLATE", "P1")
    links = {x["name"]: x["volume"]["value"] for x in d["links"]}
    assert links["Refinery production"] == 300 and links["Receipts from the Gulf Coast"] == 460 and links["Imports from Eastern Canada"] == 60
    assert links["EIA adjustment, negative"] == 20 and links["Shipments to the Gulf Coast"] == 5 and links["Implied demand"] == 828
    assert links["Rounding and unexplained"] == pytest.approx(2)
    assert flows_at(d, "P1") == (pytest.approx(860), pytest.approx(860)) and d["balance_error"] < 1e-9


@pytest.mark.parametrize("change, used, name, ends", [(-10, 838, "Stock draw", ("in:stock_change", "P1")), (10, 818, "Stock build", ("P1", "out:stock_change"))])
def test_a_stock_draw_is_supply_and_a_build_is_use(market, change, used, name, ends):
    links = {x["name"]: x for x in F.sankey(market(core(stock_change=change, product_supplied=used)), "DISTILLATE", "P1")["links"]}
    assert links[name]["volume"]["value"] == 10 and (links[name]["source"], links[name]["target"]) == ends
    assert links["Rounding and unexplained"]["volume"]["value"] == pytest.approx(2)            # the wrong side would leave 20 kb/d more


@pytest.mark.parametrize("draw", [0, 10])
def test_the_diagram_says_why_it_counts_more_than_the_balance(market, draw):
    """The note on the region is true: stock draws and shipments to other regions are the whole difference."""
    repo = market(core(adjustments=20, stock_change=-draw, product_supplied=868 + draw))
    d, supply = F.sankey(repo, "DISTILLATE", "P1"), B.get_balance(repo, "DISTILLATE", "P1", "M").values["total_supply"]
    note = by_id(d["nodes"])["P1"]["note"]
    assert flows_at(d, "P1")[0] - draw - 5 == pytest.approx(supply.loc[d["period"]]) and "stock draws" in note and "shipments" in note


def test_sankey_balances_when_the_countries_do_not_add_up(market):
    d = F.sankey(market(trade=imports(Canada=80, Netherlands=30)), "DISTILLATE", "P1")
    over = next(x for x in d["links"] if x["name"] == "Imports listed above the total")
    assert over["volume"]["value"] == pytest.approx(10) and over["source"] == "P1" and d["balance_error"] < 1e-9


@pytest.mark.parametrize("listed", [60, 100, 130])
def test_the_headline_uses_the_published_import_total(market, listed):
    """Countries that are not listed, or that add up to too much, never change how much supply a region had."""
    repo = market(trade=imports(Canada=listed))
    text, supply = F.sankey(repo, "DISTILLATE", "P1")["headline"], F.dependency(repo, "DISTILLATE", "P1")["supply"]["value"]
    assert supply == 860 and "had 860 kb/d" in text and "11.6% imports" in text


def test_one_corridor_has_one_share_on_every_panel(market):
    """A stock draw or a correction is not supply. If the diagram counted them, it would give the Gulf Coast a smaller share than the panels beside it."""
    repo = market(core(adjustments=40, stock_change=-60, product_supplied=948))
    links = {x["name"]: x["share"] for x in F.sankey(repo, "DISTILLATE", "P1")["links"]}
    assert links["Stock draw"] is None and links["EIA adjustment"] is None
    gulf = links["Receipts from the Gulf Coast"]
    assert gulf == pytest.approx(100 * 460 / 860) == pytest.approx(F.corridor(repo, "DISTILLATE", "P3", "P1")["share"]["value"])
    assert gulf == pytest.approx(next(e for e in F.network(repo, "DISTILLATE")["edges"] if e["id"] == "P3>P1")["destination_share"])
    came = [links[n] for n in links if n.startswith(("Refinery production", "Receipts", "Imports"))]
    went = [links[n] for n in ("Implied demand", "Shipments to the Gulf Coast", "Exports")]
    assert sum(came) == pytest.approx(100) and sum(went) == pytest.approx(100)


def test_the_sentence_says_that_shipments_are_still_in_the_figure(market):
    """The balance strip above the diagram takes shipments off supply, so a reader sees two figures for one month."""
    assert "distillate supply before shipments and stock changes: " in F.sankey(market(), "DISTILLATE", "P1")["headline"]
    assert "distillate supply before stock changes: " in F.sankey(market({**core(), key("move_all", "P3", "P1"): monthly(np.nan)}), "DISTILLATE", "P1")["headline"]


def test_a_stock_build_has_no_share_of_use(market):
    d = F.sankey(market(core(stock_change=10, product_supplied=818)), "DISTILLATE", "P1")
    links = {x["name"]: x["share"] for x in d["links"]}
    assert links["Stock build"] is None and links["Rounding and unexplained"] is None and links["Implied demand"] == pytest.approx(100 * 818 / 828)


@pytest.mark.data
@pytest.mark.parametrize("product", (*PRODUCTS, "ETHANOL"))
def test_real_shares_in_the_diagram_are_those_of_the_dependence_table(repo, product):
    own = {"in:field_production", "in:refinery_production", "in:biofuel_production"}
    for at in ("2026-09", "2019-02"):
        table = by_id([{**r, "id": r["region"]} for r in F.dependency(repo, product, "US", at)["regions"]])
        for region in PADDS:
            d = F.sankey(repo, product, region, at)
            came = [x for x in d["links"] if x["target"] == region]
            for name, held in (("production_share", [x for x in came if x["source"] in own]), ("receipts_share", [x for x in came if x["source"].removeprefix("in:") in PADDS])):
                assert sum(x["share"] for x in held) == pytest.approx(table[region][name] or 0, abs=0.01), (region, at, name)     # EIA rounds the total of receipts and its parts apart
            assert sum(x["share"] or 0 for x in d["links"] if x["source"] == region) == pytest.approx(100), (region, at)
        assert all(x["share"] is None for x in F.sankey(repo, product, "US", at)["links"])         # five regions together have no single supply


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_real_sankeys_balance_and_agree_with_the_balance(repo, product):
    for at in ("2026-09", "2021-02", "2014-07"):
        for region in ("US", *PADDS):
            for months in (1, 12):
                d = F.sankey(repo, product, region, at, months=months)
                ends = {x["source"] for x in d["links"]} & {x["target"] for x in d["links"]}
                assert ends and all(a == pytest.approx(b, abs=1e-6) for a, b in (flows_at(d, n) for n in ends)), (region, at)
                assert all(x["volume"]["value"] > 0 for x in d["links"])
        b = B.get_balance(repo, product, "P1", "M")
        use = "refinery_inputs" if product == "CRUDE" else "product_supplied"
        link = next(x for x in F.sankey(repo, product, "P1", at)["links"] if x["target"] == f"out:{use}")
        assert link["volume"]["value"] == pytest.approx(b.values.loc[d["period"], use]) and link["volume"]["ref"].startswith("balance:")


def test_sankey_refuses_products_that_would_count_a_barrel_twice(market):
    for product in ("GASOLINE_BC", "TOTAL"):
        with pytest.raises(ValueError, match="counted twice"):
            F.sankey(market(), product, "P1")


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------
def test_herfindahl_index():
    got = F._herfindahl(np.array([[50.0, 50.0, np.nan], [0, 100, 0], [0, 0, 0]]))
    assert got[:2] == pytest.approx([5000, 10000]) and np.isnan(got[2])


def test_dependency_splits_supply_and_names_the_largest_source(market):
    d = F.dependency(market(), "DISTILLATE", "P1")
    shares = {s["id"]: s["share"]["value"] for s in d["shares"]}
    assert shares == {k: pytest.approx(100 * v / 860) for k, v in {"production": 300, "imports": 100, "receipts": 460}.items()}
    assert d["production_cover"]["value"] == pytest.approx(100 * 300 / 828)
    assert (d["largest"]["id"], d["largest"]["kind"], d["largest"]["share"]) == ("P3>P1", "region", pytest.approx(100 * 460 / 860))
    outside = np.array([460, 60, 30, 10]) / 560
    assert d["hhi_outside"]["value"] == pytest.approx(10000 * (outside**2).sum()) and d["equal_sources"] == pytest.approx(1 / (outside**2).sum())


def test_imports_from_unlisted_countries_count_as_one_source(market):
    """EIA's total is 100 kb/d and the list adds up to 60. The other 40 came from somewhere."""
    d = F.dependency(market(trade=imports(Canada=60)), "DISTILLATE", "P1")
    outside = np.array([460, 60, 40]) / 560
    assert d["hhi_outside"]["value"] == pytest.approx(10000 * (outside**2).sum())


def test_dependency_figures_open_the_published_line(market):
    repo = market()
    d = F.dependency(repo, "DISTILLATE", "P1")
    parts = {s["id"]: s["volume"] for s in d["shares"]} | {"demand": d["demand"]}
    assert {k: q["value"] for k, q in parts.items()} == {"production": 300, "imports": 100, "receipts": 460, "demand": 828}
    for q in parts.values():
        assert q["data_class"] is DataClass.REPORTED and explain(repo, q["ref"])["value"] == pytest.approx(q["value"]), q["ref"]
    assert d["supply"]["ref"] is None                      # a sum has no single line to open


@pytest.mark.data
@pytest.mark.parametrize("product", ("DISTILLATE", "GASOLINE", "CRUDE", "ETHANOL"))
def test_every_share_can_be_followed_to_published_lines(repo, product):
    """For every region, not only for the one on screen."""
    for at in ("2026-09", "2016-03"):
        for r in F.dependency(repo, product, "US", at)["regions"]:
            total = {s: sum(x["volume"]["value"] for x in r["lines"] if x["source"] == s) for s in ("production", "ethanol", "imports", "receipts", "demand")}
            for s in ("production", "ethanol", "imports", "receipts"):
                assert total[s] == pytest.approx((r[f"{s}_share"] or 0) * r["supply"] / 100, abs=1e-6), (at, r["region"], s)
            assert total["demand"] == pytest.approx(r["demand"], abs=1e-6)
            for x in r["lines"]:
                assert explain(repo, x["volume"]["ref"])["value"] == pytest.approx(x["volume"]["value"]), x["name"]


def test_own_production_is_never_the_largest_outside_source(market):
    d = F.dependency(market(core(refinery_production=600, product_supplied=1128)), "DISTILLATE", "P1")
    assert d["shares"][0]["volume"]["value"] == 600 and (d["largest"]["id"], d["largest"]["value"]) == ("P3>P1", 460)


@pytest.mark.parametrize("production, use, cover, text", [
    (300, 828, 100 * 300 / 828, "Its own production would cover 36% of implied demand."), (-1, 527, -100 / 527, "Its own production would cover none of implied demand."),
    (300, 12, 2500, "Its own production was 25 times implied demand."), (300, -4, None, None)])
def test_own_cover_makes_sense_when_production_or_demand_is_near_zero(market, production, use, cover, text):
    """EIA's own figures: jet fuel on the East Coast was below zero in April 2020, and so is Gulf Coast use of renewable diesel in September 2026."""
    d = F.dependency(market(core(refinery_production=production, product_supplied=use)), "DISTILLATE", "P1")
    assert d["production_cover"]["value"] == (cover and pytest.approx(cover)) and (text in d["headline"] if text else "production would" not in d["headline"])
    if use < 0:
        assert "implied demand at zero or below" in d["production_cover"]["note"] and "below zero" in d["demand"]["note"]
    else:
        assert d["demand"]["note"] is None


def test_region_names_read_well_inside_a_sentence(market):
    assert [D.in_text(r) for r in ("US", "P1", "P4")] == ["the United States", "the East Coast", "the Rocky Mountain region"] and D.in_text("P4", start=True)[:3] == "The"
    assert F.network(market(), "DISTILLATE")["headline"].endswith("The Gulf Coast shipped 99% of it. The largest corridor ran from the Gulf Coast to the East Coast, with 460 kb/d.")


def test_names_abroad_read_well_inside_a_sentence(market):
    assert [D.abroad_in_text(n) for n in ("Netherlands", "Norway", "Caribbean", "US Virgin Islands", "United Kingdom", "The Gambia", "Other")] == [
        "the Netherlands", "Norway", "the Caribbean", "the US Virgin Islands", "the United Kingdom", "The Gambia", "other countries"]
    d = F.corridor(market(), "DISTILLATE", "Netherlands", "P1")
    assert d["headline"].startswith("30 kb/d of distillate moved from the Netherlands to the East Coast in June 2024") and d["origin_name"] == "Netherlands"
    assert " The Netherlands supplied 90% of it." in F.trade(market(trade=imports(Canada=10, Netherlands=90)), "DISTILLATE", "P1")["headline"]


def test_a_small_share_is_not_called_zero(market):
    assert [D.share_text(x) for x in (0.0, 0.3, 0.5, 1.4, 2.5)] == ["0%", "less than 1%", "1%", "1%", "3%"]
    assert F.corridor(market(trade=imports(Canada=97, Norway=3)), "DISTILLATE", "Norway", "P1")["headline"].endswith("It was less than 1% of East Coast supply.")


def test_links_name_countries_properly(market):
    links = F.sankey(market(trade=imports(Netherlands=90, Canada=10)), "DISTILLATE", "P1", group="country")["links"]
    assert {"Imports from the Netherlands", "Imports from Eastern Canada"} <= {x["name"] for x in links}


def test_a_small_figure_never_reads_as_zero_and_a_large_share_never_as_all():
    assert [D.kbd(v) for v in (0.02, 0.4, 5, 12.34, 1234.4)] == ["less than 0.1", "0.4", "5", "12.3", "1,234"]
    assert [D.share_text(v) for v in (0.2, 0.6, 42.4, 99.7, 100.0)] == ["less than 1%", "1%", "42%", "more than 99%", "100%"]


def test_a_blank_total_is_not_called_zero(market):
    """EIA left June blank in the total and in the list of countries."""
    known = monthly(60)
    known.iloc[-1] = np.nan
    t = F.trade(market(core() | {key("imports", "P1"): known}, {key("imports_from", "P1", "Canada"): known}), "DISTILLATE", "P1")
    assert t["total"] is None and t["headline"].startswith("EIA reported no distillate imports for the East Coast in June 2024.") and "0 kb/d" not in t["headline"]
    assert t["partners"][0]["volume"]["value"] is None
    assert t["partners"][0]["average_12"]["value"] == t["average_12"]["value"] == t["trade_regions"][0]["average_12"]["value"] == pytest.approx(60 * 336 / 366)
    none = known.fillna(0.0)
    t = F.trade(market(core() | {key("imports", "P1"): none}, {key("imports_from", "P1", "Canada"): none}), "DISTILLATE", "P1")
    assert t["total"]["value"] == 0 and t["headline"].startswith("The East Coast imported no distillate in June 2024.")


def test_texts_do_not_deny_what_eia_publishes(market):
    """Each of these was checked against EIA's own list of series: weekly crude imports by country, rail to Canada and exports by sulfur grade."""
    texts = " ".join([*D.LIMITATIONS, *(reason for _, reason in D.UNAVAILABLE), F.NO_TRADE_MODES, F.CRUDE_ORIGINS])
    for right in ("weekly trade by country is US crude imports", "except rail to and from Canada", "Pipelines publish tariffs", "counts a barrel at every regional border"):
        assert right in texts
    with pytest.raises(LookupError, match="BARREL has no movements or trade by country for RBOB."):
        D.grid(market(), "RBOB")
    assert "narrower sulfur grades" in D.no_countries("DIST_HS", "export", "P3") and "sulfur" not in D.no_countries("JET", "export", "P3")


def test_a_month_without_supply_is_said_in_plain_words(market):
    none = {**{c: 0 for c in ("refinery_production", "imports", "net_receipts", "adjustments", "exports", "receipts", "shipments")}, "product_supplied": 3, "stock_change": -3}
    still = {key(c, *ends): monthly(0) for c in ("move_all", "move_pipeline", "move_marine") for ends in (("P1", "P3"), ("P3", "P1"))}
    repo = market(core(**none) | still, imports(Canada=0))
    said = "EIA reported no distillate supply for the East Coast in June 2024."
    assert F.sankey(repo, "DISTILLATE", "P1")["headline"] == f"{said} Implied demand took 3 kb/d."
    assert F.dependency(repo, "DISTILLATE", "P1")["headline"].startswith(said)


def test_what_is_left_after_the_trade_regions_is_not_called_one():
    groups = [{"name": n, "share_12": s, "average_12": {"value": s}} for n, s in (("Other", 60.0), ("Mexico", 40.0))]
    text = F._trade_headline("DISTILLATE", "P1", "exports", pd.Timestamp("2024-06-30"), [], groups, {"value": 100.0}, 0.0)
    assert text.endswith("Over the last 12 months 60% went to countries outside the main trade regions.")


def test_shares_in_text_are_the_figures_beside_it():
    """The table and the diagram print one decimal. A sentence with other digits would look like another figure."""
    assert D.shares_text([("own", 6.4084), ("imports", 73.4539), ("regions", 20.1377)]) == "73.5% imports, 20.1% regions, 6.4% own"
    assert D.shares_text([("a", 0.0)]) == "none"
    assert [D.shares_text([("a", x), ("b", 10000 - x)]) for x in (9980, 9999, 10000)] == ["99.8% a, 0.2% b", "more than 99.9% a, less than 0.1% b", "100% a"]


@pytest.mark.data
def test_crude_by_region_does_not_guess_the_countries(repo):
    d = F.dependency(repo, "CRUDE", "P3")
    assert d["hhi_outside"]["value"] is None and d["hhi_outside"]["data_class"] is DataClass.UNAVAILABLE and "United States only" in d["hhi_outside"]["note"]
    t = F.trade(repo, "CRUDE", "P3")
    assert t["partners"] == [] and t["total"]["value"] > 0 and "United States only" in t["notes"][0] and "concentrat" not in t["notes"][0]


@pytest.mark.data
def test_imports_from_unknown_countries_are_not_called_one_source(repo):
    d = F.dependency(repo, "CRUDE", "P2")
    assert d["text"]["source"] == "BARREL cannot say which countries its imports came from." and "largest outside source" not in d["headline"]
    d = F.dependency(repo, "DISTILLATE", "P1")
    assert d["text"]["source"].startswith("Its largest outside source was the Gulf Coast, with ") and d["headline"] == " ".join(d["text"].values())


# ---------------------------------------------------------------------------
# Trade and corridors
# ---------------------------------------------------------------------------
def test_reconciliation_names_the_country_that_explains_a_gap(market):
    trade = {key("exports_to", "P1", "Chile"): monthly(40), key("exports_to", "P1", "Ecuador"): monthly(7)}
    r = F.trade(market(core(exports=40), trade), "DISTILLATE", "P1", "exports")["reconciliation"]
    assert r["gap_kb"] == pytest.approx(210) and not r["passed"] and r["matches_partner"] == "Ecuador" and r["months_passed"] == 0
    ok = F.trade(market(core(exports=47), trade), "DISTILLATE", "P1", "exports")["reconciliation"]
    assert ok["passed"] and ok["matches_partner"] is None


def test_the_total_over_twelve_months_is_eias_own(market):
    """The listed countries add up to 100 kb/d and EIA's total is 130. Their sum would leave 30 out."""
    d = F.trade(market(core(imports=130)), "DISTILLATE", "P1")
    assert sum(p["average_12"]["value"] for p in d["partners"]) == pytest.approx(100)
    assert (d["average_12"]["value"], d["previous_12"]["value"], d["change_12"]) == (pytest.approx(130), pytest.approx(130), pytest.approx(0))


def test_a_corridor_in_full(market):
    d = F.corridor(market(), "DISTILLATE", "Gulf Coast", "P1")
    assert [(m["mode"], m["volume"]["value"]) for m in d["modes"]] == [("all", 460), ("pipeline", 400), ("marine", 50), ("other", 10)]
    assert d["share"]["value"] == pytest.approx(100 * 460 / 860) and d["reverse"]["volume"]["value"] == 5
    assert d["headline"].startswith("460 kb/d of distillate moved from the Gulf Coast to the East Coast in June 2024, in line with")
    assert [o["product"] for o in d["other_products"]] == ["GASOLINE"] and len(d["seasonal"]["avg"]) == 12


def test_the_shape_of_the_year_needs_three_years_of_every_month(market):
    """Two winters do not make a season."""
    swing = pd.Series(100 + 50 * np.cos(2 * np.pi * MONTHS.month / 12), index=MONTHS)
    late, once = swing.iloc[-30:], monthly(np.nan)
    once.iloc[-15] = 900                                       # April 2023 only
    repo = market(core() | {key("move_all", "P1", "P2"): late, key("move_all", "P1", "P4"): once, key("move_all", "P1", "P5"): swing, key("move_all", "P1", "P3", "JET"): late})
    young, grown = F.corridor(repo, "DISTILLATE", "P2", "P1"), F.corridor(repo, "DISTILLATE", "P5", "P1")
    assert young["typical"] is None and F.corridor(repo, "DISTILLATE", "P4", "P1")["typical"] is None                    # nor does one cargo
    assert (grown["typical"]["peak_month"], grown["typical"]["low_month"]) == (12, 6) and grown["typical"]["swing_pct"] == pytest.approx(100)
    assert grown["typical"]["text"] == "On average over 2019 to 2023, December was the highest month and June the lowest. The gap between them was 100% of the average."
    new = F.corridor(repo, "JET", "P3", "P1")["seasonal"]      # EIA's own data began 30 months ago, so there is no five-year average at all
    assert new["avg"] == new["min"] == [None] * 12 and new["previous"][0] == pytest.approx(143.3, abs=0.1)


def test_the_shape_of_the_year_names_no_lowest_month_when_several_are_empty(market):
    winter = monthly(100).where(MONTHS.month.isin([1, 2, 12]))
    text = F.corridor(market(core() | {key("move_all", "P1", "P2"): winter}), "DISTILLATE", "P2", "P1")["typical"]["text"]
    assert text == "On average over 2019 to 2023, January was the highest month. In 9 of the 12 months nothing moved in any of these years."


def test_a_corridor_can_start_in_a_trade_region(market):
    d = F.corridor(market(), "DISTILLATE", "Mediterranean", "P1")
    assert (d["kind"], d["modes"][0]["volume"]["value"], d["modes"][0]["mode"]) == ("import", 10, "trade")
    assert F.corridor(market(), "DISTILLATE", "Turkey", "East Coast")["modes"][0]["volume"]["value"] == 10


def test_routes_give_typical_costs_and_never_name_the_carrier(market):
    d = F.corridor(market(), "DISTILLATE", "P3", "P1")
    routes = {r["mode"]: r for r in d["routes"]}
    pipe, ship = routes["pipeline"], routes["marine"]
    assert "Colonial Pipeline" in pipe["lines"] and "Products (SE) Pipe Line" in pipe["lines"] and "jet fuel" in pipe["carries"] and pipe["capacity"]["value"] > 1000
    assert ship["lines"] == [] and " to " in ship["trip"] and ship["capacity"] is None
    assert "a blend for the whole corridor" in pipe["about"] and f"for a typical trip, {ship['trip']}." in ship["about"]
    for f in (r[k] for r in (pipe, ship) for k in ("cost", "days")):
        assert 0 < f["low"] <= f["value"] <= f["high"] and f["how"] and f["sources"] and f["basis"]
    gaps = {u["field"] for u in d["unavailable"]}
    assert {"price paid for transport", "name of the carrier"} <= gaps and not gaps & {"capacity", "transportation cost", "transit time", "product compatibility"}


def test_a_past_view_leaves_out_costs_that_were_not_public_yet(market):
    routes = {r["mode"]: r for r in F.corridor(market().view("2019-06-15"), "DISTILLATE", "P3", "P1")["routes"]}
    assert routes["pipeline"]["cost"] is None and routes["pipeline"]["capacity"] is None and R.LATER in routes["pipeline"]["about"]
    assert routes["pipeline"]["days"]["value"] > 0 and routes["pipeline"]["lines"]              # distance and speed do not depend on the date


def test_a_movement_on_the_map_has_the_costs_of_its_own_mode(market):
    """The card of the pipeline ribbon shows the trip by pipeline, and not the tanker's. A total shows every way."""
    ways = lambda repo, **how: {e["id"]: e["ways"] for e in F.network(repo, "DISTILLATE", **how)["edges"]}
    now = ways(market(), by_mode=True)
    [pipe], [ship] = now["P3>P1:pipeline"], now["P3>P1:marine"]
    assert (pipe["mode"], ship["mode"]) == ("pipeline", "marine") and "Colonial Pipeline" in pipe["lines"] and ship["lines"] == []
    for f in (pipe["cost"], pipe["days"], pipe["capacity"], ship["cost"], ship["days"]):
        assert f["low"] <= f["value"] <= f["high"] and f["data_class"] and f["basis"] and f["source"]
    assert [w["mode"] for w in ways(market())["P3>P1"]] == ["pipeline", "marine"]
    [past] = ways(market().view("2019-06-15"), by_mode=True)["P3>P1:pipeline"]
    assert past["cost"] is None and past["capacity"] is None and past["days"]


@pytest.mark.parametrize("product, kind, region, other, mode", [
    ("ULSD", "domestic", "P3", "P1", "pipeline"), ("RBOB", "domestic", "P3", "P1", "pipeline"), ("ETHANOL", "domestic", "P2", "P1", "rail"), ("CRUDE", "domestic", "P2", "P3", "pipeline"),
    ("DISTILLATE", "import", "P1", "Eastern Canada", "marine"), ("CRUDE", "import", "P2", "Canada", "pipeline"), ("DISTILLATE", "export", "P3", "South America", "marine")])
def test_routes_are_found_from_either_end(product, kind, region, other, mode):
    found = {r["mode"]: r for r in R.routes(product, kind, region, other)}
    assert found[mode]["cost"]["value"] > 0


def test_a_past_view_names_only_pipelines_on_record_by_then():
    """The file has no opening dates. Marketlink opened in 2014 and Dakota Access in 2017, so a view of 2012 must not name them."""
    def pipe(view, *corridor):
        return next(r for r in R.routes("CRUDE", "domestic", *corridor, view) if r["mode"] == "pipeline")
    new = {"Marketlink", "Dakota Access and ETCO"}
    now, then, later = (pipe(d, "P2", "P3") for d in (None, date(2012, 6, 15), date(2015, 6, 15)))
    assert new <= set(now["lines"]) and R.LATER_LINES not in now["about"]
    assert not new & set(then["lines"]) and R.LATER_LINES in then["about"] and not any(n in then["about"] for n in new)
    assert new & set(later["lines"]) == {"Marketlink"}
    assert not R._on_record({"capacity": [], "transit": None}, date(2026, 1, 1)) and R._on_record({"capacity": []}, None)              # no dated record, so it is not in any past view
    assert not R._public("2014", date(2014, 6, 30)) and R._public("2014", date(2014, 12, 31)) and R._public("2016-02", date(2016, 2, 29))
    assert not R._public("2016-02 and 2021-05", date(2020, 1, 1)) and R._public("from cycle 11 of 2026", None) and R._public("", date(1990, 1, 1))
    assert "Double H from crude to natural gas liquids" in pipe(None, "P2", "P4")["about"] and "row ID" not in pipe(None, "P2", "P4")["about"]


def test_routes_say_nothing_where_the_file_is_silent(market):
    assert R.routes("DISTILLATE", "export", "P4", "Mediterranean") == [] and R.routes("DISTILLATE", "domestic", "P1", "P4") == [] and R.routes("TOTAL", "domestic", "P3", "P1") == []
    assert "Colonial Pipeline" not in {n for r in R.routes("CRUDE", "domestic", "P3", "P1") for n in r["lines"]}
    gaps = {u["field"] for u in F.corridor(market(), "DISTILLATE", "Turkey", "P1")["unavailable"]}
    assert "capacity" in gaps                              # the file has a cost for this trip, but no capacity


@pytest.mark.parametrize("origin, destination, error, text", [
    ("P1", "P1", ValueError, "two different places"), ("Canada", "Netherlands", ValueError, "at least one US region"), ("P1A", "P3", ValueError, "whole regions"),
    ("P3", "US", ValueError, "cancel out"), ("Narnia", "P1", LookupError, "does not know 'Narnia'"), ("P4", "P1", LookupError, "never reported"), ("P1", "Netherlands", LookupError, "exports by country")])
def test_corridor_problems_are_explained(market, origin, destination, error, text):
    with pytest.raises(error, match=text):
        F.corridor(market(), "DISTILLATE", origin, destination)


# ---------------------------------------------------------------------------
# Real data and the API
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_references_lead_back_to_the_same_number(repo):
    d = F.network(repo, "DISTILLATE", group="country")
    refs = [e["volume"] for e in d["edges"][:12]] + [n[k] for n in d["nodes"] for k in ("receipts", "shipments", "net_receipts", "imports", "exports") if n[k]]
    for product, region in (("DISTILLATE", "P1"), ("GASOLINE", "P1"), ("JET", "P5"), ("CRUDE", "P3"), ("ETHANOL", "P2")):
        x = F.dependency(repo, product, region)
        refs += [x["demand"], *(s["volume"] for s in x["shares"])]
    checked = [q for q in refs if q["ref"]]
    assert len(checked) > 40
    for q in checked:
        assert explain(repo, q["ref"])["value"] == pytest.approx(q["value"]), q["ref"]


@pytest.mark.data
def test_gulf_to_east_coast_is_the_largest_product_corridor(repo):
    for product in ("GASOLINE", "DISTILLATE", "JET"):
        assert F.network(repo, product, scope="domestic")["edges"][0]["id"] == "P3>P1"


@pytest.fixture(scope="module")
def client():
    return TestClient(create_app())


@pytest.mark.data
@pytest.mark.parametrize("path, query", [
    ("network", {"product": "DISTILLATE"}), ("network", {"product": "RBOB"}), ("network", {"product": "GASOLINE", "group": "country", "months": 12}), ("network", {"product": "CRUDE", "scope": "domestic", "by_mode": True}),
    ("sankey", {"product": "GASOLINE", "region": "P1"}), ("sankey", {"product": "CRUDE"}), ("corridor", {"product": "GASOLINE", "origin": "Northwest Europe", "destination": "P1"}),
    ("corridor", {"product": "DISTILLATE", "origin": "P3", "destination": "P1"}), ("dependency", {"product": "JET", "region": "P5"}), ("dependency", {"product": "CRUDE", "region": "P2"}),
    ("trade", {"product": "DISTILLATE", "region": "P3", "direction": "exports"}), ("trade", {"product": "CRUDE"})])
def test_endpoints_answer_now_and_in_the_past(client, path, query):
    assert "flows" not in client.app.state.failed_routers
    now, then = client.get(f"/api/flows/{path}", params=query), client.get(f"/api/flows/{path}", params={**query, "as_of": "2019-06-15"})
    assert now.status_code == then.status_code == 200, (now.text[:300], then.text[:300])
    assert then.json()["period"] == "2019-03-31" and now.json()["period"] > "2026"
    for d in (now.json(), then.json()):
        assert d["headline"] and d["method"] and d["limitations"] and d["released_at"]
        assert all(line["dates"][-1] <= d["period"] for line in d.get("history", []) if line["dates"])


@pytest.mark.data
@pytest.mark.parametrize("path, query, status, text", [
    ("sankey", {"product": "TOTAL"}, 422, "counted twice"), ("dependency", {"product": "GASOLINE_BC", "region": "P1"}, 422, "total motor gasoline"),
    ("trade", {"product": "DISTILLATE", "region": "P1A"}, 422, "East Coast"), ("network", {"product": "NAPHTHA"}, 404, "Unknown product"), ("network", {"region": "P9"}, 404, "Unknown region"),
    ("corridor", {"product": "CRUDE", "origin": "Canada", "destination": "P2"}, 404, "United States as the destination"), ("network", {"at": "soon"}, 422, "not a date")])
def test_problems_are_explained_in_plain_language(client, path, query, status, text):
    r = client.get(f"/api/flows/{path}", params=query)
    assert r.status_code == status and text in r.json()["error"]
