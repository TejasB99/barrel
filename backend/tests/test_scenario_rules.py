"""Rules that every scenario keeps, whatever the user asks for.

No flow falls below zero, no barrel counts twice, a band holds its path, and dates and words follow the numbers
that the run used. The market is made up (see ``scenario_market.py``), so every answer here can be worked out by hand.
"""

from __future__ import annotations

import re
from dataclasses import replace

import numpy as np
import pytest
import scenario_market as K
from test_scenario_engine import CUT, LESS_IMPORTS, MORE_DEMAND, OUTAGE, gap, line, market, run, scenario  # noqa: F401

from barrel.core.taxonomy import CORE_PRODUCTS, PADDS
from barrel.scenario import baseline as BL
from barrel.scenario import engine as N
from barrel.scenario import evidence as E
from barrel.scenario import results as O
from barrel.scenario import reverse as V
from barrel.scenario import saved
from barrel.scenario.shocks import P, R

AT_ONCE = dict(delay_days=0, ramp_days=0)
NO_CRUDE = dict(type="supply_change", region="P2", product="CRUDE", size=-100, unit="%", days=90)
STORM = dict(type="hurricane", region="P3", days=7)
#: Name -> shocks, and what else the scenario holds.
EXTREME = {
    "no crude, and lower runs as well": ([NO_CRUDE, dict(type="utilization_cut", region="P2", points=60, days=90)], {}),
    "no crude": ([NO_CRUDE], {}),
    "an outage larger than the region": ([dict(type="refinery_outage", region="P4", capacity_kbd=2000), dict(type="supply_change", region="P4", product="JET", size=-100, unit="%", days=30)], {}),
    "two responses that cut the same exports": ([LESS_IMPORTS], {"responses": [dict(type="exports", region="P1", product="DISTILLATE", limit_kbd=500, **AT_ONCE)] * 2}),
    "two responses on one route": ([dict(type="demand_change", region="P3", product="DISTILLATE", size=900, unit="kb/d", days=60)], {
        "responses": [dict(type=kind, region="P3", product="DISTILLATE", partner="P1", limit_kbd=5000, **AT_ONCE) for kind in ("receipts", "runs")], "overrides": [{"id": "response.r2.route", "central": 5000}]}),
    "two responses that stop all demand": ([dict(type="supply_change", region="P1", product="GASOLINE", size=-100, unit="%", days=90)], {
        "responses": [dict(type="demand", region="P1", product="GASOLINE", limit_kbd=9000, **AT_ONCE)] * 2, "overrides": [{"id": "ethanol.P1", "central": 20}]}),          # twice the ethanol that the baseline holds
    "a storm that stops everything": ([{**STORM, "days": 40, "refining_pct": 100, "imports_pct": 100, "exports_pct": 100, "movements_pct": 100, "crude_output_pct": 100, "demand_pct": 100}], {"share_loss": True, "responses": None}),
}


@pytest.fixture
def nearly_empty(make_repo, monkeypatch):
    """East Coast gasoline stocks are less than 2 MMbbl above the lowest level on record."""
    low = lambda key, s: s - 20.0 * (s.index >= "2025-01-01") if key == ("W", "stocks_end", "GASOLINE", "P1") else s
    return K.market(make_repo, monkeypatch, "nearly empty", low)


def view(x: dict, part: str, region: str, product: str) -> dict:
    """One region and product in a part of the result, such as its cells or paths."""
    return next(y for y in x[part] if (y["region"], y["product"]) == (region, product))


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", EXTREME)
def test_no_flow_ever_falls_below_zero(market, name):
    shocks, extra = EXTREME[name]
    r = run(market, *shocks, **{"responses": [], **extra})
    assert r.accounting.closes and r.main.unmet.min() >= 0 and r.main.runs_cut.min() >= 0
    for flow, change in N.line_changes(r.main, r.days).items():
        if flow in BL.GROSS or flow == "refinery_production":
            assert (r.base.flow(flow, r.days)[..., None] + change).min() > -1e-6, flow
    for (o, d, p), change in r.main.ledger.corridors.items():
        assert (r.base.corridor(r.days)[:, o, d, p][:, None] + change).min() > -1e-6, (PADDS[o], PADDS[d], CORE_PRODUCTS[p])


def test_a_region_loses_no_more_fuel_than_it_makes(market):
    r = run(market, dict(type="refinery_outage", region="P4", capacity_kbd=2000, days=14), responses=[])
    made = r.base.flow("refinery_production", 1)[0, R["P4"]]
    assert line(r, "refinery_inputs", "P4", "CRUDE")[:14] == pytest.approx(-600)            # every barrel of crude that it runs
    for product, share in {"GASOLINE": 0.45, "DISTILLATE": 0.30, "JET": 0.10}.items():
        assert line(r, "refinery_production", "P4", product)[:14] == pytest.approx(-min(600 * share, made[P[product]])), product
    assert any("would cut Rocky Mountain jet fuel production by 60 kb/d, but the baseline carries only 30" in w for w in r.ctx.warnings), r.ctx.warnings
    entry, = O.production_effects(r, O.shock_moves(r))                                      # the table shows the real loss, and not what the yield asks for
    assert next((x["rate"], x["volume"]) for x in entry["rows"] if x["product"] == "JET") == pytest.approx((30, 30 * 14 / 1000))


def test_a_flow_that_stops_for_a_season_gives_no_warning(make_repo, monkeypatch):
    """A cut of half the imports takes nothing in a month without imports. That is not a limit worth a sentence."""
    summer = K.market(make_repo, monkeypatch, "no imports in August", lambda key, s: s.where(s.index.month != 8, 0.0) if key == ("M", "imports", "JET", "P1") else s)
    r = run(summer, dict(type="import_cut", region="P1", product="JET", size=50, unit="%", days=60), responses=[])
    usual = r.base.flow("imports", r.days)[:, R["P1"], P["JET"]]
    assert usual[:60].min() == 0 < usual[:60].max() and not r.ctx.warnings and r.accounting.closes


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
def test_two_responses_never_use_the_same_barrel(market):
    ask = dict(type="exports", region="P1", product="DISTILLATE", limit_kbd=500, **AT_ONCE)
    r = run(market, LESS_IMPORTS, responses=[ask, ask])
    assert [r.main.volumes[i][:, 0].max() for i in ("r1", "r2")] == pytest.approx([25, 25])   # the region exports 50 kb/d, so that is all they can share
    assert line(r, "exports", "P1", "DISTILLATE").min() == pytest.approx(-50) and r.accounting.closes


def test_a_demand_response_keeps_to_its_size_and_counts_the_ethanol(market):
    r = run(market, {**MORE_DEMAND, "size": 500}, responses=[dict(type="demand", region="P1", product="GASOLINE", limit_kbd=100, **AT_ONCE)])
    assert r.main.volumes["r1"][:, 0].max() == pytest.approx(100) and r.main.helped["r1"][:, 0].max() == pytest.approx(90)      # 10% of gasoline demand is ethanol
    assert line(r, "product_supplied", "P1", "GASOLINE")[:20] == pytest.approx(500 - 100) and line(r, "ethanol_blended", "P1", "GASOLINE")[:20] == pytest.approx(50 - 10)


def test_the_longest_run_of_a_response_counts_from_its_first_day_at_work(market):
    r = run(market, LESS_IMPORTS, responses=[dict(type="exports", region="P1", product="DISTILLATE", delay_days=10, ramp_days=0, limit_kbd=20, max_days=5)])
    assert np.flatnonzero(r.main.volumes["r1"][:, 0]).tolist() == [10, 11, 12, 13, 14]


# ---------------------------------------------------------------------------
# Ranking and bands
# ---------------------------------------------------------------------------
def test_the_ranking_shows_what_a_run_with_that_value_gives(market):
    """Also for a length of 11.2 or 16.8 days. More from the Gulf Coast waits until the cut ends, so that length also moves the largest gap, about a month later."""
    shocks = (CUT, dict(type="demand_change", region="P1", product="DISTILLATE", size=150, unit="kb/d", days=60))
    x = O.build(market, N.run(market, scenario(*shocks)))
    known, own = {a["id"]: a for a in x["assumptions"]}, [y["spec"] for y in x["responses"]]
    rows = {row["id"]: row for row in x["sensitivity"]["rows"]}
    assert {"shock.s1.days", "shock.s1.size"} <= set(rows) and any(id.endswith(".delay") for id in rows) and known["shock.s1.days"]["high"] == pytest.approx(16.8)
    for id, row in rows.items():
        for side in ("low", "high"):
            alone = run(market, *shocks, responses=own, overrides=[{"id": id, "central": known[id][side]}])
            assert row[side]["result"] == pytest.approx(gap(alone, "P1", "DISTILLATE").min(), abs=1e-9), (id, side)


def test_the_band_of_the_country_holds_the_errors_of_every_region(market):
    """A shock in one region makes the baseline of the other four no more certain."""
    x = O.build(market, N.run(market, scenario({**MORE_DEMAND, "start": "2025-08-15"}, responses=[])))
    path, first = view(x, "paths", "US", "GASOLINE"), x["dates"].index("2025-08-15")
    near = np.subtract(path["high"], path["low"])[first - 4 : first + 4]                      # the four days on each side
    assert near.min() > 0.9 * near.max() > 0


def test_a_band_stops_at_the_lowest_level_on_record(nearly_empty):
    r = N.run(nearly_empty, scenario({**MORE_DEMAND, "start": "2025-08-01", "days": 30}, responses=[], overrides=[{"id": N.BASELINE_ERROR, "central": 3}]))
    v = O.views(nearly_empty, r)["P1", "GASOLINE"]
    lowest, first = K.LOWEST * 60, r.offset + 1
    assert v.level.min() > lowest and v.low[:first].min() == pytest.approx(lowest) == v.low[first:].min()       # past errors would go lower, before the shock and after it
    assert O.usual_miss(r, v) > 0.3


def test_a_band_always_reaches_its_path(market):
    """In every draw the tanks can go lower than in the central case, so the path lies outside eight draws in ten."""
    own = [{"id": "floor.P1.GASOLINE", "low": 30}, {"id": N.BASELINE_ERROR, "central": 0}]
    r = N.run(market, scenario(dict(type="supply_change", region="P1", product="GASOLINE", size=-900, days=60), responses=[], overrides=own))
    v = O.views(market, r)["P1", "GASOLINE"]
    assert np.percentile(r.many.gap[-1, r.cell(R["P1"], P["GASOLINE"]), r.cases.first_draw :], 90) < v.gap[-1] - 0.1
    path = v.level + v.gap
    assert (v.low <= path).all() and (path <= v.high).all() and (v.gap_low <= v.gap).all() and (v.gap <= v.gap_high).all()


def test_a_band_never_comes_from_another_region(market):
    """Nobody shares the loss in the central case, but the range says that buyers could."""
    r = N.run(market, scenario(OUTAGE, responses=[], share_loss=True, overrides=[{"id": N.PASSED, "low": 0, "central": 0, "high": 100}]))
    x = O.build(market, r)
    crude, buyer = view(x, "cells", "P3", "CRUDE"), view(x, "cells", "P1", "DISTILLATE")
    assert 0 < crude["gap_low"] <= crude["gap"] <= crude["gap_high"] and buyer["gap"] == 0 and r.main.gap.shape[1] == r.many.gap.shape[1]


def test_working_in_parts_changes_no_number(market, monkeypatch):
    ask = scenario(OUTAGE, CUT)
    whole = N.run(market, ask).many
    monkeypatch.setattr(N, "PART", whole.gap.size // 7)
    parts = N.run(market, ask).many
    assert np.array_equal(whole.gap, parts.gap) and np.array_equal(whole.error, parts.error)


def test_the_band_of_a_reverse_test_holds_its_path_and_stops_at_the_lowest_level(market):
    q = dict(question="loss", product="GASOLINE", target="record_low", days=60, overrides=[{"id": N.BASELINE_ERROR, "central": 3}])
    paths = V.solve(market, V.ReverseQuestion.model_validate(q))["paths"]
    low, path, high = (np.array(paths[k], dtype=float) for k in ("low", "result", "high"))
    assert (low <= path).all() and (path <= high).all() and low.min() == pytest.approx(K.LOWEST * 60) and (high - low).max() > 1


# ---------------------------------------------------------------------------
# Dates and words
# ---------------------------------------------------------------------------
def test_dates_and_words_follow_a_changed_assumption(market):
    late = dict(type="import_delay", region="P1", product="GASOLINE", days=10, delay_days=10)
    own = [{"id": "shock.s1.days", "central": 20}, {"id": "shock.s1.size", "central": 250}, {"id": "shock.s2.delay", "central": 16}]
    x = O.build(market, run(market, CUT, late, responses=[], overrides=own))
    one, two = x["shocks"]
    assert (one["label"], one["end"]) == ("East Coast distillate receipts 250 kb/d lower", "2025-07-30") and x["window"] == {"start": "2025-07-11", "end": "2025-07-30", "days": 20}
    assert two["label"] == "East Coast gasoline imports 16 days late" and "arrive 16 days after they were due" in x["sentences"][0]
    receipts = next(row for row in view(x, "balances", "P1", "DISTILLATE")["rows"] if row["id"] == "net_receipts")
    assert receipts["change"][0] == pytest.approx(-250) and view(x, "cells", "P1", "DISTILLATE")["end_change"] == pytest.approx(-5.0)


def test_a_chosen_refinery_is_named_by_its_own_region(market):
    x = O.build(market, run(market, dict(type="refinery_outage", refinery_id="A1", region="P1"), responses=[]))
    assert x["shocks"][0]["label"] == "Gulf Coast refinery outage" and x["shocks"][0]["regions"] == ["P3"]


def test_a_storm_is_over_when_its_ports_have_recovered(market):
    storm = O.build(market, run(market, {**STORM, "other_recovery_days": 12}, responses=[]))["shocks"][0]
    assert (storm["start"], storm["end"], storm["recovered"]) == ("2025-07-11", "2025-07-17", "2025-07-29")
    slow = run(market, {**STORM, "other_recovery_days": 40}, responses=[], horizon_days=50)
    assert any("lasts beyond the end of the scenario" in w for w in slow.ctx.warnings)


def test_buyers_share_what_the_shock_takes_and_not_runs_that_stop_later(market):
    x = O.build(market, run(market, dict(type="refinery_outage", region="P2", capacity_kbd=300, days=14), NO_CRUDE, responses=[], share_loss=True))
    assert [y["shock"] for y in x["production"]] == ["s1", None]                            # crude runs out as well, and stops more plants
    assert view(x, "downstream", "P2", "GASOLINE")["volume"] == pytest.approx(300 * 0.90 * 0.45 * 14 / 1000)


def test_a_band_that_reaches_past_baseline_says_so(market):
    x = O.build(market, N.run(market, scenario(OUTAGE, dict(type="supply_change", region="P3", product="JET", size=26.5, days=14), responses=[])))
    words = view(x, "readings", "P3", "JET")["sentences"]
    assert view(x, "cells", "P3", "JET")["gap"] < 0 < view(x, "cells", "P3", "JET")["gap_high"]
    assert any(re.search(r"The 80% band on that day runs from 0\.\d+ MMbbl below baseline to 0\.\d+ MMbbl above it\.", s) for s in words), words


def test_a_fuel_that_sells_less_in_the_cold_says_so(market):
    x = O.build(market, run(market, dict(type="cold_snap", region="P2", degrees=15, days=10), responses=[], overrides=[{"id": "cold.P2.DISTILLATE", "central": -3}]))
    assert view(x, "cells", "P2", "DISTILLATE")["end_change"] == pytest.approx(0.45) and "takes away about 3 kb/d of demand" in x["sentences"][0]


def test_shocks_almost_a_year_apart_still_fit_on_later_dates(market):
    ask = scenario({**CUT, "start": "2025-06-20"}, {**OUTAGE, "start": "2026-06-10"}, horizon_days=364)         # 355 days apart, and the first is now in the past
    later, _ = saved.moved(ask, BL.get_baseline(market))
    assert [str(s.start) for s in later.shocks] == ["2025-07-06", "2026-06-26"]             # the last one starts on the last day that BARREL can project
    assert N.run(market, later, bands=False).accounting.closes


# ---------------------------------------------------------------------------
# Words
# ---------------------------------------------------------------------------
def test_facts_say_the_same_as_the_sentences(market):
    """300 kb/d at 90% for 14 days is 3.78 MMbbl of crude, and the yields are 45, 30 and 10%."""
    here = view(O.build(market, N.run(market, scenario(OUTAGE, share_loss=True, horizon_days=330))), "readings", "P3", "GASOLINE")
    facts, words = {f["label"]: f["text"] for f in here["facts"]}, " ".join(here["sentences"])
    assert facts["Not refined"] == "3.78 MMbbl of crude: 1.70 gasoline, 1.13 distillate, 0.38 jet fuel" and "3.78 MMbbl less crude" in words
    assert facts["Back at baseline"] in words and facts["Buyers get less"].split(" to other")[0] in words
    assert facts["With no response"].split(" below")[0] in here["headline"] and "just as large" in words and facts["Largest help"].split(", up to ")[1] in words
    assert re.search(r"^\d+\.\d on .+ than in the baseline$", facts["Days of supply"]), facts
    numbers = lambda text: set(re.findall(r"\d[\d,]*(?:\.\d+)?", text))
    assert all(numbers(f["text"]) <= numbers(f"{here['headline']} {words}") for f in here["facts"] if f["text"] and f["id"] not in {"cover", "quiet"})          # the sentences leave out days of supply and the day of the gap with no response


def test_a_change_that_no_figure_shows_is_called_small(market):
    x = O.build(market, run(market, {**CUT, "size": 0.2}, responses=[]))
    here = view(x, "readings", "P1", "DISTILLATE")
    assert view(x, "cells", "P1", "DISTILLATE")["changed"] and here["headline"] == "This scenario changes East Coast distillate stocks by less than 0.01 MMbbl." and not here["sentences"]


def test_no_range_runs_from_a_figure_to_the_same_figure(market):
    late = dict(type="import_delay", region="P1", product="GASOLINE", days=14, delay_days=10)
    for x in (O.build(market, N.run(market, scenario(s, responses=None))) for s in (late, CUT, OUTAGE, MORE_DEMAND)):
        for r in x["readings"]:
            assert not re.search(r"from (\S+ MMbbl) to \1", " ".join(r["sentences"])) and not any(re.match(r"(\S+) to \1 ", f["text"] or "") for f in r["facts"]), r["sentences"]


def test_the_words_name_the_level_that_stocks_stop_at(market):
    """It is the lowest level on record. Where the baseline itself goes lower, stocks stop at its lowest point instead."""
    r = run(market, CUT, responses=[])
    v, floor = O.views(market, r)["P1", "DISTILLATE"], r.ctx.book.items["floor.P1.DISTILLATE"]
    assert O.bottom(r, v)[0] == f"{O.volume(floor.central)}, the lowest level on record"
    r.ctx.book.items["floor.P1.DISTILLATE"] = replace(floor, central=float(v.level.min()) + 3)
    assert O.bottom(r, v)[0].startswith(f"{O.volume(v.level[r.offset + 1:].min())}. That is the lowest point of the baseline") and O.bottom(r, v)[1] == "the lowest point of the baseline"


def test_volumes_in_words_have_the_digits_of_the_tables():
    """Two decimals below ten and one from there up, as on every screen. Only the usual size of an error is a rough figure."""
    assert [O.volume(x) for x in (0.3045, -1.243, 9.994, 9.996, 59.37)] == ["0.30 MMbbl", "1.24 MMbbl", "9.99 MMbbl", "10.0 MMbbl", "59.4 MMbbl"]
    assert [O.about(x) for x in (0.814, 3.71, 11.04)] == ["0.81 MMbbl", "3.7 MMbbl", "11.0 MMbbl"] and O.rounded(np.array([-0.30454931, -0.00001])) == [-0.3045, 0.0]


def test_a_surplus_that_stays_says_where_it_comes_from(market):
    """More refining for one fuel makes the others as well, so their stocks end above baseline. A reader who only scans the facts sees why."""
    help_ = dict(type="runs", region="P1", product="GASOLINE", delay_days=0, ramp_days=0, limit_kbd=200)
    here = view(O.build(market, run(market, dict(type="import_cut", region="P1", product="GASOLINE", size=100, days=14), responses=[help_])), "readings", "P1", "DISTILLATE")
    assert next(f["text"] for f in here["facts"] if f["id"] == "back").endswith("above, because the extra refinery runs for gasoline also make distillate"), here["facts"]


def test_late_cargoes_that_meet_their_replacement_say_so(market):
    """Extra supply fills the gap while the cargoes are away. When they arrive after all, stocks end above baseline."""
    help_ = dict(type="exports", region="P1", product="GASOLINE", delay_days=0, ramp_days=0, limit_kbd=14)
    late = dict(type="import_delay", region="P1", product="GASOLINE", days=14, delay_days=20)
    here = view(O.build(market, run(market, late, responses=[help_])), "readings", "P1", "GASOLINE")
    assert next(f["text"] for f in here["facts"] if f["id"] == "back").endswith("above, because the late cargoes arrive on top of the extra supply"), here["facts"]


def test_a_flow_names_the_months_that_its_baseline_starts_from(market):
    """So a reader can follow a figure of the baseline back to three published ones. In this market every month is the same."""
    x = O.build(market, run(market, CUT, responses=[]))
    recent = {r["id"]: r["recent"] for r in view(x, "balances", "P1", "DISTILLATE")["rows"]}
    assert recent["imports"] == [150] * 3 and recent["product_supplied"] == [1200] * 3 and recent["net_receipts"] == pytest.approx([800 + 50 - 60] * 3)
    assert not any(recent[line] for line in ("stocks_begin", "stocks_end", "total_supply", "balancing", "days_supply"))
    assert next(r for r in view(x, "balances", "US", "DISTILLATE")["rows"] if r["id"] == "imports")["recent"] == [180] * 3


def test_values_carry_no_decimals_that_say_nothing():
    said = [O.amount(*x) for x in ((91.62, "kb/d"), (300.0, "kb/d"), (14.0, "days"), (16.8, "days"), (100.0, "%"), (31.63, "%"), (1200.0, "kb/d"), (-3.5, "MMbbl"))]
    assert said == ["91.6 kb/d", "300 kb/d", "14 days", "16.8 days", "100%", "31.6%", "1,200 kb/d", "−3.5 MMbbl"]
    # A figure that was rounded keeps its zeros, so the bar chart and the table beside it print the same.
    assert [O.amount(-3.4968, "MMbbl"), O.amount(-3.402, "MMbbl"), O.amount(91.02, "kb/d")] == ["−3.50 MMbbl", "−3.40 MMbbl", "91.0 kb/d"]
    assert E.product_name("LPG") == "Propane, propylene and butanes" and E.product_name("DISTILLATE") == "Distillate fuel oil"
