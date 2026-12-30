"""The scenario engine: exact accounting, yields, floors, responses, assumptions and bands.

The market is made up (see ``scenario_market.py``), so every answer here can be worked out by hand.
"""

from __future__ import annotations

import json
import re
import sys

import numpy as np
import pandas as pd
import pytest
import scenario_market as K

from barrel.config import get_settings
from barrel.core.taxonomy import CORE_PRODUCTS, PADDS, DataClass
from barrel.scenario import baseline as BL
from barrel.scenario import compare as C
from barrel.scenario import engine as N
from barrel.scenario import evidence as E
from barrel.scenario import results as O
from barrel.scenario import templates as T
from barrel.scenario.shocks import FUELS, REFINING, SHOCK_NAMES, P, R, Scenario, ScenarioFocus

CUT = dict(type="corridor_cut", destination="P1", product="DISTILLATE", size=100, days=14)
OUTAGE = dict(type="refinery_outage", region="P3", capacity_kbd=300, days=14)
LESS_IMPORTS = dict(type="import_cut", region="P1", product="DISTILLATE", size=100, days=14)
MORE_DEMAND = dict(type="demand_change", region="P1", product="GASOLINE", size=100, unit="kb/d", days=20)
EVERY_SHOCK = {
    "refinery_outage": OUTAGE, "unit_outage": dict(type="unit_outage", region="P3", capacity_kbd=300, unit="FCC"), "utilization_cut": dict(type="utilization_cut", region="P2", points=10), "corridor_cut": CUT,
    "import_cut": LESS_IMPORTS, "import_delay": dict(type="import_delay", region="P1", product="GASOLINE", delay_days=10), "export_change": dict(type="export_change", region="P3", product="DISTILLATE", size=200, days=30),
    "demand_change": MORE_DEMAND, "cold_snap": dict(type="cold_snap", region="P2", degrees=15, days=10), "hurricane": dict(type="hurricane", region="P3", days=7, recovery="gradual", recovery_days=42),
    "spec_transition": dict(type="spec_transition", region="P1", days=30), "supply_change": dict(type="supply_change", region="P5", product="JET", size=-150, days=30, recovery="linear", recovery_days=10),
}


@pytest.fixture
def market(make_repo, monkeypatch):
    return K.market(make_repo, monkeypatch)


def scenario(*shocks, **kw) -> Scenario:
    """The region that loses refining takes the whole loss from its own tanks unless a test says otherwise, so that one table of yields gives the answer."""
    return Scenario.model_validate({"name": "Test", "share_loss": False, "shocks": list(shocks), **kw})


def run(repo, *shocks, **kw) -> N.Run:
    """The central case and the case with no response, without the random draws."""
    return N.run(repo, scenario(*shocks, **kw), bands=False)


def gap(r: N.Run, region: str, product: str, case: int = 0) -> np.ndarray:
    """Stocks minus baseline in MMbbl, from the day before the first shock."""
    i = r.cell(R[region], P[product])
    return np.zeros(r.days + 1) if i is None else r.main.gap[:, i, case]


def line(r: N.Run, name: str, region: str, product: str) -> np.ndarray:
    """Change in one balance line in kb/d, from the first day of the shock."""
    return r.main.ledger.lines[name][:, R[region], P[product], 0]


def level(r: N.Run, region: str, product: str) -> np.ndarray:
    return r.base.stocks[: r.days + 1, R[region], P[product]] + gap(r, region, product)


# ---------------------------------------------------------------------------
# Three shocks with a known answer, as scenarios
# ---------------------------------------------------------------------------
def test_a_100_kbd_cut_for_14_days_takes_exactly_1_4_million_barrels(market):
    r = run(market, CUT, responses=[])
    g = gap(r, "P1", "DISTILLATE")
    assert g[:15] == pytest.approx(-0.1 * np.arange(15), abs=1e-12)         # a tenth of a million barrels each day
    assert g[14:] == pytest.approx(-1.4, abs=1e-12)                         # and nothing brings them back
    cell = next(x for x in O.build(market, r)["cells"] if (x["region"], x["product"]) == ("P1", "DISTILLATE"))
    assert cell["gap"] == cell["gap_no_response"] == cell["last_change"] == pytest.approx(-1.4, abs=1e-12)
    assert cell["replacement"] == pytest.approx(1.4) and not cell["recovered"]


def test_less_refining_reaches_products_only_through_yields(market):
    r = run(market, OUTAGE, responses=[])
    crude = 300 * 0.90 * 14 / 1000                                          # capacity x utilization x days
    assert gap(r, "P3", "CRUDE")[-1] == pytest.approx(crude)                # the crude that is not run stays in the tanks
    for product, share in {"GASOLINE": 0.45, "DISTILLATE": 0.30, "JET": 0.10}.items():
        assert gap(r, "P3", product)[-1] == pytest.approx(-crude * share), product
    entry, = O.production_effects(r, O.shock_moves(r))
    assert entry["crude"] == pytest.approx(crude) and entry["crude_rate"] == pytest.approx(270)
    assert {x["product"]: x["yield_pct"] for x in entry["rows"]} == pytest.approx(K.YIELDS)
    assert entry["period"] == "July 2022, 2023 and 2024" and entry["total_pct"] == pytest.approx(100)


def test_a_smaller_movement_shows_at_both_ends(market):
    r = run(market, CUT, responses=[])
    kept = {o: gap(r, o, "DISTILLATE") for o in ("P2", "P3", "P4", "P5")}
    assert sum(kept.values()) == pytest.approx(-gap(r, "P1", "DISTILLATE"), abs=1e-12)
    sent = {o: K.move("DISTILLATE", o, "P1") for o in kept}                 # origins share the cut in proportion to what they send
    assert {o: g[-1] for o, g in kept.items()} == pytest.approx({o: 1.4 * v / sum(sent.values()) for o, v in sent.items()}, abs=1e-12)
    rows = {(x["origin"], x["destination"]): x for x in O.corridor_changes(r)}
    assert set(rows) == {("P2", "P1"), ("P3", "P1")}
    assert rows["P3", "P1"]["baseline"] == pytest.approx(800) and rows["P3", "P1"]["scenario"] == pytest.approx(800 - 100 * 800 / 850)
    assert sum(x["change"] for x in rows.values()) == pytest.approx(-100) and sum(x["volume"] for x in rows.values()) == pytest.approx(-1.4)


# ---------------------------------------------------------------------------
# Accounting
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("kind", EVERY_SHOCK)
def test_every_kind_of_shock_conserves_barrels(market, monkeypatch, kind):
    K.install_process_model(monkeypatch)
    assert set(EVERY_SHOCK) == set(SHOCK_NAMES)
    r = run(market, EVERY_SHOCK[kind])                                      # with the responses that BARREL suggests
    assert r.accounting.closes and r.accounting.stocks_mmbbl < 1e-9 and r.accounting.receipts_kbd < 1e-6
    if "net_receipts" in r.main.ledger.lines:
        assert np.abs(r.main.ledger.lines["net_receipts"].sum(axis=1)).max() < 1e-9
    # Rebuild every stock once more, from nothing but the table on screen.
    spans, moved = O.periods(r), False
    for t in O.balance_tables(r, spans):
        rows = {x["id"]: x for x in t["rows"]}
        for k, span in enumerate(spans):
            for which in ("baseline", "scenario"):
                net = sum(x["sign"] * x[which][k] for x in t["rows"] if x["side"] != "position")
                assert rows["stocks_begin"][which][k] + net * span["days"] / 1000 == pytest.approx(rows["stocks_end"][which][k], abs=5e-4), (t["region"], t["product"], span["id"])
                assert rows["total_supply"][which][k] - rows["total_disposition"][which][k] == pytest.approx(rows["stock_change"][which][k], abs=5e-3)
        moved |= any(abs(x) > 0.01 for x in rows["stocks_end"]["change"])
        if t["region"] == "US":
            assert rows["net_receipts"]["scenario"] == pytest.approx([0] * len(spans), abs=1e-3)
    assert moved


@pytest.mark.parametrize("pair", [(CUT, MORE_DEMAND), (OUTAGE, dict(type="export_change", region="P3", product="DISTILLATE", size=200, days=10, start="2025-08-01")),
                                  (LESS_IMPORTS, dict(type="corridor_cut", origin="P3", destination="P1", product="DISTILLATE", size=10, unit="%", days=30))])
def test_two_shocks_together_equal_the_sum_of_their_parts(market, pair):
    both, *alone = (run(market, *shocks, responses=[]) for shocks in (pair, pair[:1], pair[1:]))
    whole = lambda r, *cell: np.r_[np.zeros(r.offset), gap(r, *cell)]
    for region in PADDS:
        for product in CORE_PRODUCTS:
            assert whole(both, region, product) == pytest.approx(sum(whole(r, region, product) for r in alone), abs=1e-9), (region, product)
    assert not both.ctx.warnings and not both.main.unmet.any()


def test_stocks_stop_at_the_lowest_level_on_record_and_the_rest_is_unmet_demand(market):
    r = run(market, dict(type="supply_change", region="P1", product="DISTILLATE", size=-1000, days=60), responses=[])
    unmet = r.main.unmet[:, r.cell(R["P1"], P["DISTILLATE"]), 0]
    assert level(r, "P1", "DISTILLATE").min() == pytest.approx(K.LOWEST * 30) and unmet.sum() > 0
    assert unmet[: np.flatnonzero(unmet)[0]].sum() == 0
    assert -gap(r, "P1", "DISTILLATE")[-1] + unmet.sum() / 1000 == pytest.approx(60.0)       # every barrel is accounted for
    assert r.accounting.closes
    x = O.build(market, r)
    rows = next({y["id"]: y for y in t["rows"]} for t in x["balances"] if (t["region"], t["product"]) == ("P1", "DISTILLATE"))
    assert rows["unmet_demand"]["scenario"][1] == pytest.approx(unmet.sum() / x["periods"][1]["days"], abs=1e-3) and rows["unmet_demand"]["baseline"][1] == 0
    assert any("lowest level on record" in s and "unmet demand" in s for s in x["sentences"])


def test_refineries_run_less_when_crude_runs_out(market):
    r = run(market, dict(type="supply_change", region="P5", product="CRUDE", size=-1500, days=45), responses=[])
    cut = r.main.runs_cut[:, R["P5"], 0]
    assert cut.sum() > 0 and level(r, "P5", "CRUDE").min() == pytest.approx(K.LOWEST * 48)
    assert gap(r, "P5", "CRUDE")[-1] == pytest.approx((cut.sum() - 1500 * 45) / 1000)
    for product, share in {"GASOLINE": 0.45, "DISTILLATE": 0.30, "JET": 0.10}.items():
        assert line(r, "refinery_production", "P5", product) == pytest.approx(-cut * share), product
        i = r.cell(R["P5"], P[product])                                     # this is so much that fuel tanks run low too
        assert gap(r, "P5", product)[-1] == pytest.approx((r.main.unmet[:, i, 0].sum() - cut.sum() * share) / 1000), product


def test_a_cut_never_takes_more_than_the_flow_carries(market):
    r = run(market, {**LESS_IMPORTS, "size": 400}, responses=[])
    assert gap(r, "P1", "DISTILLATE")[-1] == pytest.approx(-150 * 14 / 1000)
    assert any("would cut East Coast distillate imports by 400 kb/d, but the baseline carries only 150" in w for w in r.ctx.warnings)
    twice = run(market, LESS_IMPORTS, LESS_IMPORTS, responses=[])
    assert gap(twice, "P1", "DISTILLATE")[-1] == pytest.approx(-150 * 14 / 1000)
    vessels = run(market, {**CUT, "mode": "marine", "size": 500}, responses=[])              # vessels carry 20% of 850 kb/d
    assert gap(vessels, "P1", "DISTILLATE")[-1] == pytest.approx(-0.2 * 850 * 14 / 1000)


# ---------------------------------------------------------------------------
# What each shock means
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("extra", [{}, {"utilization_pct": 110}, {"share_pct": 50}, {"recovery": "gradual", "recovery_days": 30}])
def test_300_kbd_of_crude_capacity_is_never_300_kbd_of_gasoline(market, extra):
    r = N.run(market, scenario({**OUTAGE, **extra}, responses=[]))
    crude, lost = -line(r, "refinery_inputs", "P3", "CRUDE").min(), -line(r, "refinery_production", "P3", "GASOLINE")
    assert lost.max() == pytest.approx(0.45 * crude) and 0 < lost.max() < 150
    fuels = -r.main.ledger.lines["refinery_production"][:, R["P3"], :, 0].sum(axis=1)
    assert fuels.max() == pytest.approx(0.85 * crude)                                        # fewer barrels of fuel than of crude
    draws = r.many.gap[14, r.cell(R["P3"], P["GASOLINE"]), r.cases.first_draw :]
    assert 0 < -draws.max() and -draws.min() < 0.5 * 330 * 14 / 1000                         # in every random draw as well


def test_a_real_refinery_brings_its_own_region_and_capacity(market):
    r = run(market, dict(type="refinery_outage", refinery_id="A1", region="P1", days=14, share_pct=50), responses=[])
    assert gap(r, "P3", "CRUDE")[-1] == pytest.approx(300 * 0.5 * 0.9 * 14 / 1000) and not gap(r, "P1", "CRUDE").any()
    assert r.ctx.book.items["shock.s1.size"].data_class is DataClass.REPORTED
    for id, words in {"A9": "no refinery with this id", "A2": "no crude capacity for Test Hill"}.items():
        with pytest.raises(LookupError, match=words):
            run(market, dict(type="refinery_outage", refinery_id=id))


def test_unit_outages_come_from_the_process_model(market, monkeypatch):
    K.install_process_model(monkeypatch)
    unit = lambda name, **kw: run(market, dict(type="unit_outage", region="P3", capacity_kbd=300, unit=name, days=14, **kw), responses=[])
    cat, hydro = unit("FCC"), unit("hydrocracker")
    feed = 300 * 0.9 * 14 / 1000
    assert gap(cat, "P3", "GASOLINE")[-1] == pytest.approx(-0.15 * feed) and gap(hydro, "P3", "DISTILLATE")[-1] == pytest.approx(-0.08 * feed)
    assert gap(cat, "P3", "GASOLINE")[-1] < gap(hydro, "P3", "GASOLINE")[-1]                 # the cracker costs more gasoline
    assert gap(cat, "P3", "JET")[-1] + gap(cat, "P3", "DISTILLATE")[-1] > gap(hydro, "P3", "JET")[-1] + gap(hydro, "P3", "DISTILLATE")[-1]
    assert not gap(cat, "P3", "CRUDE").any()                                                 # crude runs do not change
    assert gap(unit("FCC", available_pct=50), "P3", "GASOLINE")[-1] == pytest.approx(-0.075 * feed)
    entry, = O.production_effects(cat, O.shock_moves(cat))
    assert entry["label"] == "Gulf Coast catalytic cracker outage at a 300 kb/d refinery"
    assert {x["product"]: round(x["volume"], 4) for x in entry["rows"]} == {"GASOLINE_FIN": round(0.15 * feed, 4), "DISTILLATE": round(0.02 * feed, 4), "JET": 0.0, "RESID": round(-0.14 * feed, 4)}
    with pytest.raises(LookupError, match="shows no effect"):
        unit("ALKY")


def test_every_unit_in_the_reference_file_has_a_plain_name():
    listed = json.loads((get_settings().reference_dir / "refining_process.json").read_text(encoding="utf-8"))["units"]
    assert set(E.UNIT_NAMES) == {u["id"] for u in listed}
    assert E.unit_id("Hydrocracker") == "HCU" and E.unit_id("hdt diesel") == "HDT_DIESEL"


def test_a_missing_process_model_is_explained(market, monkeypatch):
    monkeypatch.setitem(sys.modules, "barrel.refining", None)                                # Python then says that the module does not exist
    monkeypatch.delitem(sys.modules, "barrel.refining.process", raising=False)
    with pytest.raises(LookupError, match="process model is not installed"):
        run(market, dict(type="unit_outage", region="P3", capacity_kbd=300))
    found = {t.id: t for t in T.templates(market)}
    assert found["unit-outages"].reason == E.NO_MODEL and found["refinery-outage"].reason is None


def test_late_imports_move_barrels_in_time_and_keep_the_total(market):
    late = dict(type="import_delay", region="P1", product="GASOLINE", days=14, delay_days=10)
    r = run(market, late, responses=[])
    change, g = line(r, "imports", "P1", "GASOLINE"), gap(r, "P1", "GASOLINE")
    assert change.sum() == pytest.approx(0, abs=1e-9) and change[:10] == pytest.approx(-500) and change[14:24] == pytest.approx(500)
    assert g.min() == pytest.approx(-5.0) and g[24:] == pytest.approx(0, abs=1e-9)           # 500 kb/d for ten days, and then all of it back
    assert r.main.at_sea == pytest.approx(0, abs=1e-9)
    cut_off = run(market, {**late, "delay_days": 40}, responses=[], horizon_days=28)
    assert cut_off.main.at_sea == pytest.approx(7.0) and gap(cut_off, "P1", "GASOLINE")[-1] == pytest.approx(-7.0)
    assert O.build(market, cut_off)["accounting"]["at_sea"] == pytest.approx(7.0)


def test_cold_raises_demand_by_the_slope_measured_on_past_winters(market):
    fit = E.cold_sensitivity(market, "P2", "DISTILLATE")
    assert fit.slope == pytest.approx(K.COLD_SLOPE, abs=0.05)
    r = run(market, dict(type="cold_snap", region="P2", degrees=15, days=10), responses=[])
    assert gap(r, "P2", "DISTILLATE")[-1] == pytest.approx(-fit.slope * 15 * 10 / 1000)
    assert r.ctx.book.items["cold.P2.DISTILLATE"].data_class is DataClass.ESTIMATED


def test_a_hurricane_stops_plants_ports_pipelines_and_fields_together(market):
    storm = dict(type="hurricane", region="P3", days=5, refining_pct=40, imports_pct=30, exports_pct=20, movements_pct=10, crude_output_pct=8, demand_pct=2, other_recovery_days=0)
    r = run(market, storm, responses=[])
    first = lambda name, product: line(r, name, "P3", product)[0]
    assert first("refinery_inputs", "CRUDE") == pytest.approx(-0.40 * 9000) and first("refinery_production", "JET") == pytest.approx(-0.40 * 9000 * 0.10)
    assert first("imports", "CRUDE") == pytest.approx(-0.30 * 1300) and first("exports", "DISTILLATE") == pytest.approx(-0.20 * 1200)
    assert first("field_production", "CRUDE") == pytest.approx(-0.08 * 9500) and first("product_supplied", "GASOLINE") == pytest.approx(-0.02 * 1400)
    assert first("net_receipts", "JET") == pytest.approx(0.10 * (480 + 60 + 10)) and line(r, "net_receipts", "P1", "JET")[0] == pytest.approx(-48)
    history = E.storm_history(market)
    assert history.worst == pytest.approx({"Isaac": 10, "Harvey": 30, "Laura": 20, "Ida": 15}) and history.sentence in r.ctx.book.items["shock.s1.refining"].basis


def test_ethanol_covers_its_share_of_extra_gasoline_demand(market):
    r = run(market, MORE_DEMAND, responses=[])
    assert gap(r, "P1", "GASOLINE")[-1] == pytest.approx(-100 * 20 / 1000 * (1 - 290 / 2900))


@pytest.mark.parametrize("recovery, days, more", [("immediate", 0, 0), ("linear", 9, 4.5), ("gradual", 9, sum((1 - k / 10) ** 2 for k in range(1, 10)))])
def test_recovery_adds_to_the_loss(market, recovery, days, more):
    r = run(market, {**LESS_IMPORTS, "recovery": recovery, "recovery_days": days}, responses=[])
    assert gap(r, "P1", "DISTILLATE")[-1] == pytest.approx(-100 * (14 + more) / 1000)
    assert line(r, "imports", "P1", "DISTILLATE")[14 + days :] == pytest.approx(0)


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
def test_a_response_waits_builds_up_and_stops_at_baseline(market):
    r = run(market, LESS_IMPORTS, responses=[dict(type="exports", region="P1", product="DISTILLATE", delay_days=10, ramp_days=5, limit_kbd=40)])
    used = r.main.volumes["r1"][:, 0]
    assert used[:10] == pytest.approx(0) and used[10:16] == pytest.approx([8, 16, 24, 32, 40, 40])
    assert used.max() <= 40 + 1e-9 and used.sum() == pytest.approx(1400)                     # it replaces what was lost, and no more
    assert gap(r, "P1", "DISTILLATE").max() <= 1e-9 and gap(r, "P1", "DISTILLATE")[-1] == pytest.approx(0, abs=1e-9)
    assert gap(r, "P1", "DISTILLATE", N.Cases.QUIET)[-1] == pytest.approx(-1.4)              # the second case shows the shock with no response


def test_help_from_another_region_lowers_stocks_there(market):
    r = run(market, LESS_IMPORTS, responses=[dict(type="receipts", region="P1", product="DISTILLATE", partner="P3", delay_days=0, ramp_days=0, limit_kbd=60)])
    assert gap(r, "P1", "DISTILLATE") + gap(r, "P3", "DISTILLATE") == pytest.approx(np.minimum(np.arange(r.days + 1), 14) * -0.1)
    assert gap(r, "P3", "DISTILLATE")[-1] == pytest.approx(-1.4)


def test_higher_runs_use_crude_and_make_every_fuel(market):
    r = run(market, LESS_IMPORTS, responses=[dict(type="runs", region="P1", product="DISTILLATE", partner="P3", delay_days=0, ramp_days=0, limit_kbd=200)])
    crude = r.main.volumes["r1"][:, 0].sum() / 1000
    assert crude == pytest.approx(1.4 / 0.30) and gap(r, "P3", "CRUDE")[-1] == pytest.approx(-crude)
    assert gap(r, "P3", "GASOLINE")[-1] == pytest.approx(0.45 * crude) and gap(r, "P3", "DISTILLATE")[-1] == pytest.approx(0, abs=1e-9)
    assert gap(r, "P1", "DISTILLATE")[-1] == pytest.approx(0, abs=1e-9) and r.accounting.closes


def test_suggested_responses_use_half_of_the_room_that_history_shows(market):
    x = {y["type"]: y for y in O.lever_rows(run(market, CUT)) if y["region"] == "P1" and y["product"] == "DISTILLATE"}
    pick = lambda kind: tuple(round(x[kind][k], 6) for k in ("baseline", "best", "room", "limit"))
    assert pick("imports") == (150, 300, 150, 75) and pick("exports") == (50, 25, 25, 12.5)
    assert not x["demand"]["enabled"] and x["imports"]["enabled"] and all(y["suggested"] and y["basis"] for y in x.values())


def test_a_flow_that_a_shock_holds_down_cannot_also_rise(market):
    r = run(market, LESS_IMPORTS, responses=[dict(type="imports", region="P1", product="DISTILLATE")])
    more = r.main.volumes["r1"][:, 0]
    assert more[: 14 + 21] == pytest.approx(0) and more[14 + 21] > 0                         # the cut lasts 14 days, and a new cargo needs 21 more


# ---------------------------------------------------------------------------
# Assumptions and bands
# ---------------------------------------------------------------------------
def test_every_assumption_has_a_range_a_class_and_a_reason(market):
    x = O.build(market, N.run(market, scenario(OUTAGE, CUT)))
    assert len(x["assumptions"]) > 15 and len({a["id"] for a in x["assumptions"]}) == len(x["assumptions"])
    for a in x["assumptions"]:
        assert a["low"] <= a["central"] <= a["high"] and a["label"] and a["unit"] and len(a["basis"]) > 5, a["id"]
        assert a["data_class"] in {c.value for c in DataClass} and not a["changed"]
    found = {a["id"]: a for a in x["assumptions"]}["yield.P3.GASOLINE"]
    assert (found["low"], found["central"], found["high"]) == pytest.approx((44, 45, 46)) and found["data_class"] == "DERIVED" and found["refs"]


def test_a_changed_assumption_moves_the_result_and_is_marked(market):
    own = [{"id": "yield.P3.GASOLINE", "central": 54}, {"id": "yield.P2.JET", "central": 9}]
    plain, changed = run(market, OUTAGE, responses=[]), run(market, OUTAGE, responses=[], overrides=own)
    assert gap(changed, "P3", "GASOLINE")[-1] == pytest.approx(gap(plain, "P3", "GASOLINE")[-1] * 54 / 45)
    assert gap(changed, "P3", "JET")[-1] == pytest.approx(gap(plain, "P3", "JET")[-1])
    a = changed.ctx.book.items["yield.P3.GASOLINE"]
    assert a.changed and a.low < 54 < a.high and "BARREL's value was 45%" in a.basis
    row, own_row = ({x["id"]: x for x in O.assumption_rows(r.ctx.book)}["yield.P3.GASOLINE"] for r in (changed, plain))
    assert row["original"] == {"low": row["low"], "central": own_row["central"], "high": row["high"]} and own_row["original"] is None
    tight = {x["id"]: x for x in O.assumption_rows(run(market, OUTAGE, responses=[], overrides=[{"id": "yield.P3.GASOLINE", "central": 54, "low": 53}]).ctx.book)}["yield.P3.GASOLINE"]
    assert tight["low"] == 53 and tight["original"] == row["original"]                    # what each field goes back to
    only = {x["id"]: x for x in O.assumption_rows(run(market, OUTAGE, responses=[], overrides=[{"id": "yield.P3.GASOLINE", "low": 41}]).ctx.book)}["yield.P3.GASOLINE"]
    assert only["central"] == own_row["central"] and only["basis"].startswith("You changed the range. BARREL's range was ") and (only["least"], only["most"]) == (0, 100)
    assert "You changed an assumption that this scenario does not use: yield.P2.JET." in O.build(market, changed)["warnings"]
    for bad, words in (({"central": 120}, "each value must be between 0 and 100%"), ({"low": 60}, "low value must not be above"), ({"central": float("nan")}, "finite number")):
        with pytest.raises(ValueError, match=words):
            run(market, OUTAGE, overrides=[{"id": "yield.P3.GASOLINE", **bad}])


def test_the_same_input_always_gives_the_same_answer(market, make_repo):
    ask, again = scenario(OUTAGE, CUT, MORE_DEMAND), make_repo(K.series())
    again.store.tables |= {"refineries": K.refineries(), "degree_days": K.degree_days()}
    first, second, third = (json.dumps(O.build(repo, N.run(repo, ask)), sort_keys=True) for repo in (market, market, again))
    assert first == second == third


def test_the_band_comes_from_the_ranges_and_holds_the_central_case(market):
    r = N.run(market, scenario(OUTAGE))
    x = O.build(market, r)
    assert r.cases.draws == x["band"]["draws"] == 500 and x["band"]["level"] == 80 and x["band"]["covers"] and x["band"]["leaves_out"]
    cell = next(c for c in x["cells"] if (c["region"], c["product"]) == ("P3", "GASOLINE"))
    assert cell["gap_low"] < cell["gap"] < cell["gap_high"] < 0
    v = r.cases.values["yield.P3.GASOLINE"][r.cases.first_draw :]
    assert 44 <= v.min() < 45 < v.max() <= 46 and v.mean() == pytest.approx(45, abs=0.02)
    # With every range closed, nothing is left to vary.
    shut = [{"id": a.id, "low": a.central, "central": a.central, "high": a.central} for a in r.ctx.book.items.values() if a.id != N.BASELINE_ERROR]
    fixed = N.run(market, scenario(OUTAGE, overrides=[*shut, {"id": N.BASELINE_ERROR, "central": 0}]))
    assert np.ptp(fixed.many.gap[:, :, fixed.cases.first_draw :], axis=2).max() < 1e-9


def test_one_assumption_never_changes_the_draws_of_another(market):
    before = N.run(market, scenario(OUTAGE)).cases
    after = N.run(market, scenario(OUTAGE, CUT, overrides=[{"id": "yield.P3.JET", "central": 8}])).cases
    draws = lambda c, id: c.values[id][c.first_draw :]
    assert (draws(before, "yield.P3.GASOLINE") == draws(after, "yield.P3.GASOLINE")).all() and (draws(before, "yield.P3.JET") != draws(after, "yield.P3.JET")).any()


def test_the_sensitivity_ranks_what_moves_the_result_most(market):
    s = O.build(market, N.run(market, scenario(OUTAGE, responses=[])))["sensitivity"]
    swings = [x["swing"] for x in s["rows"]]
    assert swings == sorted(swings, reverse=True) and s["measure"].startswith("Largest gap to baseline")
    size = next(x for x in s["rows"] if x["id"] == "shock.s1.size")
    assert size["low"]["result"] == pytest.approx(0.8 * s["base"]) and size["high"]["result"] == pytest.approx(1.2 * s["base"])


# ---------------------------------------------------------------------------
# The baseline
# ---------------------------------------------------------------------------
def test_baseline_flows_reproduce_the_stock_path(market):
    b = BL.get_baseline(market)
    net = sum(sign * b.flow(name, 120) for name, sign in BL.LINES.items()) + b.balancing(120)
    assert b.stocks[:1] + np.cumsum(net, axis=0) / 1000 == pytest.approx(b.stocks[1:121])
    assert b.origin == K.WEEKS[-1] and b.stocks[0, R["P1"], P["DISTILLATE"]] == pytest.approx(K.stocks("DISTILLATE", "P1").iloc[-1])
    for (component, product), values in K.FLOWS.items():                                     # the flows are the ones in the table
        if product in {"JET", "CRUDE"} and component != "adjustments":
            assert b.flow(component, 90)[-1, :, P[product]] == pytest.approx(values), (component, product)
    assert b.flow("net_receipts", 120).sum(axis=1) == pytest.approx(0, abs=1e-9)


def test_a_past_view_uses_nothing_published_later(market, make_repo):
    """Figures that came out after the date can be anything at all, and the baseline does not notice."""
    day = "2024-03-05"                                                                       # the report for 1 March comes out a day later
    noise = lambda key, s: s.where(s.index < "2024-03-01", s * 3) if key[0] == "W" else s.where(s.index < "2024-01-01", s * 3)
    past, wild = BL.get_baseline(market.view(day)), BL.get_baseline(make_repo(K.series(noise)).view(day))
    assert past.origin == wild.origin == pd.Timestamp("2024-03-01") - pd.Timedelta(days=7) and past.flows_through == wild.flows_through < pd.Timestamp("2024-01-01")
    assert (past.stocks == wild.stocks).all() and (past.corridors == wild.corridors).all() and all((past.flows[k] == wild.flows[k]).all() for k in past.flows)
    assert np.array_equal(past.errors, wild.errors, equal_nan=True)


def test_a_missing_month_is_skipped_and_never_counted_as_zero():
    months = np.full((60, 2), 100.0)
    months[-1, 0] = np.nan                                                                   # not published yet
    months[-3:, 1] = np.nan                                                                  # no longer published
    rates, known = BL.project(months, np.array([1, 2]))
    assert rates[:, 0] == pytest.approx(100) and known.tolist() == [True, False]


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("shocks, extra, words", [
    ([{**CUT, "days": 0}], {}, r"Shock 1 \(movement between regions\): length must be between 1 and 180 days. You entered 0."),
    ([{**CUT, "size": -5}], {}, "size of the cut must be between 0.1 and 10,000 kb/d"),
    ([{**CUT, "size": 150, "unit": "%"}], {}, "must be between 0.1 and 100%"),
    ([{**CUT, "size": float("nan")}], {}, "finite number"),
    ([{**CUT, "origin": "P1"}], {}, "two different regions"),
    ([{**CUT, "origin": "P5"}], {}, "nothing to cut"),
    ([{**CUT, "start": "2025-06-01"}], {}, "stocks are already known to 27 June 2025. Choose a start from 28 June 2025"),
    ([{**CUT, "start": "2026-01-01"}], {}, "after the scenario ends"),
    ([{**CUT, "recovery": "linear"}], {}, "give the recovery a length in days"),
    ([{**CUT, "label": "x" * 81}], {}, "up to 80 ordinary characters"),
    ([{**CUT, "id": "s1"}, {**CUT, "id": "s1"}], {}, "same id"),
    ([{**CUT, "id": "../x"}], {}, "is not valid"),
    ([CUT] * 13, {}, "up to 12 shocks"),
    ([dict(type="refinery_outage")], {}, "needs a refinery or a crude capacity"),
    ([dict(type="demand_change", product="CRUDE")], {}, "Crude demand is refinery runs"),
    ([dict(type="import_cut", region="P2", product="JET")], {}, "no jet fuel imports for the Midwest"),
    ([dict(type="supply_change", size=0)], {}, "other than zero"),
    ([dict(type="hurricane", refining_pct=0, imports_pct=0, exports_pct=0, movements_pct=0, crude_output_pct=0)], {}, "at least one effect"),
    ([CUT], {"horizon_days": 20}, "horizon must be between 28 and 364 days"),
    ([CUT], {"draws": 100}, "random draws must be between 400 and 2,000"),
    ([CUT], {"name": "  "}, "Give the scenario a name"),
    ([CUT], {"name": "x" * 81}, "up to 80 characters"),
    ([CUT], {"name": "a\x00b"}, "cannot be shown"),
    ([CUT], {"responses": [dict(type="runs", region="P1", product="CRUDE")]}, "Choose a product instead"),
    ([CUT], {"responses": [dict(type="imports", region="P1", product="DISTILLATE", delay_days=-1)]}, r"Response 1 \(more imports\): starts after must be between 0 and 180 days"),
])
def test_a_bad_request_gets_a_clear_message(market, shocks, extra, words):
    with pytest.raises(ValueError, match=words):
        run(market, *shocks, **extra)


def test_a_scenario_without_shocks_is_the_baseline(market):
    x = O.build(market, N.run(market, scenario()))
    assert x["headline"] == "This scenario has no shock yet. The chart shows the baseline." and x["window"] is None and x["band"] is None
    assert not any(c["changed"] for c in x["cells"]) and all(p["scenario"] == p["baseline"] for p in x["paths"])
    off = O.build(market, N.run(market, scenario({**CUT, "enabled": False})))
    assert not any(c["changed"] for c in off["cells"]) and [s["enabled"] for s in off["shocks"]] == [False]


# ---------------------------------------------------------------------------
# What the screen gets
# ---------------------------------------------------------------------------
def test_the_result_states_the_scenario_and_predicts_nothing(market, monkeypatch):
    K.install_process_model(monkeypatch)
    for shock in EVERY_SHOCK.values():
        x = O.build(market, N.run(market, scenario(shock)))
        assert x["headline"].startswith("In this scenario, ") and 1 <= len(x["sentences"]) <= 5 and x["data_class"] == "SCENARIO"
        text = " ".join([x["headline"], *x["sentences"]])
        assert not re.search(r"\$|\bprices?\b|\bnan\b|\bNone\b|  |\.\.|\bwill\b", text), text


def test_the_overlay_repeats_the_shocked_balance_in_workbook_rows(market):
    from barrel.analytics.balances import MONTHLY

    x = O.build(market, N.run(market, scenario(CUT, responses=[])))
    o = x["overlay"]
    cells = {(c["region"], c["product"]): c for c in o["cells"]}
    assert set(cells) == {("P1", "DISTILLATE"), ("P2", "DISTILLATE"), ("P3", "DISTILLATE")}      # the country as a whole does not change
    assert cells["P1", "DISTILLATE"]["end_change"] == cells["P1", "DISTILLATE"]["gap"] == pytest.approx(-1.4) and o["days"] == 14
    b = next(b for b in o["balance"] if b["region"] == "P1")
    assert b["opening"] + (b["supply"] - b["disposition"]) * 14 / 1000 == pytest.approx(b["closing"], abs=5e-4)
    lines = {y["id"]: y for y in b["lines"]}
    assert lines["net_receipts"]["change"] == pytest.approx(-100) and {r.id for r in MONTHLY["DISTILLATE"]} <= set(lines)
    assert sum(c["change"] for c in o["corridors"]) == pytest.approx(-100)


def test_downstream_buyers_share_the_loss_in_proportion(market):
    x = O.build(market, N.run(market, scenario(OUTAGE)))
    d = next(d for d in x["downstream"] if d["product"] == "DISTILLATE")
    assert d["region"] == "P3" and sum(r["share_pct"] for r in d["rows"]) == pytest.approx(100) and sum(r["volume"] for r in d["rows"]) == pytest.approx(d["volume"])
    share = {r["region"] or r["kind"]: r["share_pct"] for r in d["rows"]}
    total = 900 + 1200 + 800 + 200 + 40                                                      # own demand, exports, P1, P2 and P5
    assert share == pytest.approx({"P3": 90000 / total, "exports": 120000 / total, "P1": 80000 / total, "P2": 20000 / total, "P5": 4000 / total})


@pytest.mark.parametrize("passed", [100, 50])
def test_buyers_who_share_the_loss_see_their_stocks_fall(market, passed):
    plain = [{"id": N.PASSED, "central": passed}, {"id": N.PASSED_AFTER, "central": 0}, {"id": N.EXPORTS_FIRST, "central": 1}]
    alone, shared = (O.build(market, run(market, OUTAGE, responses=[], **kw)) for kw in ({}, {"share_loss": True, "overrides": plain}))
    end = lambda x: {c["region"]: c["end_change"] for c in x["cells"] if c["product"] == "DISTILLATE"}
    lost = 300 * 0.90 * 0.30 * 14 / 1000                                                    # capacity x utilization x yield x days, in MMbbl
    part = lambda kbd: lost * passed / 100 * kbd / (900 + 1200 + 800 + 200 + 40)             # own demand, exports, P1, P2 and P5
    others = {"P1": -part(800), "P2": -part(200), "P5": -part(40)}
    assert end(alone) == pytest.approx({"P1": 0, "P2": 0, "P3": -lost, "P4": 0, "P5": 0, "US": -lost}, abs=1e-12)
    assert end(shared) == pytest.approx({**others, "P4": 0, "P3": -lost - sum(others.values()) + part(1200), "US": -lost + part(1200)}, abs=1e-12)
    # The table of buyers shows the same volumes, and every barrel has a line.
    d = next(d for d in shared["downstream"] if d["product"] == "DISTILLATE")
    volumes = {r["region"] or r["kind"]: r["volume"] for r in d["rows"]}
    assert volumes == pytest.approx({"exports": part(1200), **{r: -end(shared)[r] for r in ("P1", "P2", "P3", "P5")}}) and sum(volumes.values()) == pytest.approx(lost)
    exports = next(r for b in shared["balances"] if (b["region"], b["product"]) == ("P3", "DISTILLATE") for r in b["rows"] if r["id"] == "exports")
    assert exports["change"][0] * 14 / 1000 == pytest.approx(-part(1200), abs=1e-5)
    assert shared["accounting"]["closes"] and "Buyers share the loss: " in shared["sentences"][0] and "Buyers" not in " ".join(alone["sentences"])


@pytest.mark.parametrize("kind", REFINING)
def test_a_shared_loss_still_balances_when_the_market_responds(market, monkeypatch, kind):
    K.install_process_model(monkeypatch)
    r = run(market, EVERY_SHOCK[kind], dict(type="export_change", region="P3", product="DISTILLATE", size=-1100, days=30), share_loss=True)
    assert r.accounting.closes and r.accounting.stocks_mmbbl < 1e-9
    for region in {"P1", "P2"} - {EVERY_SHOCK[kind]["region"]}:                              # every buyer has less. P3 has more, because this test also cuts its exports
        assert gap(r, region, "DISTILLATE").min() < -0.001, region
    for (o, d, p), change in r.main.ledger.corridors.items():                                # two cuts to one flow never add up to more than it carries
        assert (r.base.corridor(r.days)[:, o, d, p] + change[:, 0]).min() > -1e-6
    assert (r.base.flow("exports", r.days) + r.main.ledger.lines["exports"][..., 0]).min() > -1e-6


def test_every_region_and_product_has_a_reading_that_does_not_depend_on_the_focus(market):
    ask = dict(share_loss=True, draws=400)
    plain, asked = (O.build(market, N.run(market, scenario(OUTAGE, **ask, focus=focus))) for focus in (None, {"region": "P1", "product": "DISTILLATE"}))
    assert len(plain["readings"]) == 24 and plain["readings"] == asked["readings"] and plain["assumptions"] == asked["assumptions"]
    assert plain["focus"] == plain["largest"] == asked["largest"] != asked["focus"]
    parts = ("headline", "sentences", "baseline", "fixes", "sensitivity")
    for x in (plain, asked):                                                                 # the main part of the answer is the reading of its focus
        mine = next(r for r in x["readings"] if (r["region"], r["product"]) == (x["focus"]["region"], x["focus"]["product"]))
        assert {k: x[k] for k in parts} == {k: mine[k] for k in parts}
    still = next(r for r in plain["readings"] if (r["region"], r["product"]) == ("P4", "JET"))
    assert still["headline"] == "Nothing in this scenario changes Rocky Mountain jet fuel stocks." and still["sentences"] == [] and still["fixes"] is None


def test_the_largest_gap_is_the_largest_that_the_screen_shows(market):
    """A response can close most of the loss in one region. The largest gap is then elsewhere, and no headline reports a larger one."""
    west = dict(type="supply_change", region="P5", product="JET", size=-90, days=14)
    helped = [dict(type="exports", region="P1", product="DISTILLATE", delay_days=3, limit_kbd=40)]
    alone, both = (O.build(market, N.run(market, scenario(CUT, west, responses=r), bands=False)) for r in ([], helped))
    for x, place in ((alone, ("P1", "DISTILLATE")), (both, ("P5", "JET"))):
        fuels = {(c["region"], c["product"]): c["gap"] for c in x["cells"] if c["region"] != "US" and c["product"] != "CRUDE"}
        assert (x["largest"]["region"], x["largest"]["product"]) == place == min(fuels, key=fuels.get)
    assert next(c["gap_no_response"] for c in both["cells"] if (c["region"], c["product"]) == ("P1", "DISTILLATE")) == pytest.approx(-1.4)


def test_the_result_says_why_a_response_for_one_fuel_moves_another(market):
    """Higher runs for gasoline make distillate as well and use crude, so those stocks do not end at baseline."""
    x = O.build(market, run(market, {**LESS_IMPORTS, "product": "GASOLINE"}, responses=[dict(type="runs", region="P1", product="GASOLINE", delay_days=0, ramp_days=0, limit_kbd=100)]))
    words = {r["product"]: " ".join(r["sentences"]) for r in x["readings"] if r["region"] == "P1"}
    assert re.search(r"above baseline when the scenario ends on [^.]+, because the extra refinery runs for gasoline also make distillate\.", words["DISTILLATE"])
    assert re.search(r"below baseline when the scenario ends on [^.]+, because the extra refinery runs use crude\.", words["CRUDE"])
    assert "because the extra" not in words["GASOLINE"] and not any("because the extra" in s for r in x["readings"] if r["region"] == "P2" for s in r["sentences"])


def test_each_changed_line_names_the_assumption_that_moves_it(market):
    x = O.build(market, run(market, OUTAGE, MORE_DEMAND, share_loss=True))
    known, lines = {a["id"] for a in x["assumptions"]}, {(b["region"], b["product"], l["id"]): l for b in x["overlay"]["balance"] for l in b["lines"]}
    for key, l in lines.items():
        assert (l["assumption"] in known) if abs(l["change"]) > 0.01 else l["assumption"] is None or abs(l["change"]) > 0.0005, key
    of = lambda region, product, line: lines[region, product, line]["assumption"]
    assert of("P3", "CRUDE", "refinery_inputs") == of("P3", "GASOLINE", "refinery_production") == of("P3", "JET", "total_supply") == "shock.s1.size"
    assert of("P3", "DISTILLATE", "exports") == of("P1", "DISTILLATE", "net_receipts") == of("P1", "DISTILLATE", "stocks_end") == N.PASSED
    assert of("P1", "GASOLINE", "product_supplied") == of("P1", "GASOLINE", "ethanol_blended") == "shock.s2.size" and of("P1", "GASOLINE", "stocks_begin") is None


def test_sharing_changes_nothing_without_a_refinery_loss(market):
    plain, shared = run(market, CUT), run(market, CUT, share_loss=True)
    assert N.PASSED not in shared.ctx.book.items and gap(plain, "P1", "DISTILLATE").tolist() == gap(shared, "P1", "DISTILLATE").tolist()


def test_days_of_supply_divide_stocks_by_the_demand_of_that_day(market):
    cell = lambda x, product: next(c for c in x["cells"] if (c["region"], c["product"]) == ("P1", product))
    x = O.build(market, run(market, CUT, MORE_DEMAND, responses=[]))
    less, more = cell(x, "DISTILLATE"), cell(x, "GASOLINE")
    assert less["cover"] == pytest.approx(less["gap_level"] * 1000 / 1200) and less["cover_baseline"] == pytest.approx(less["gap_baseline"] * 1000 / 1200)
    assert less["cover"] - less["cover_baseline"] == pytest.approx(-1400 / 1200)
    assert more["cover"] == pytest.approx(more["gap_level"] * 1000 / 3000) and more["cover_baseline"] == pytest.approx(more["gap_baseline"] * 1000 / 2900)      # demand is 100 kb/d higher in the scenario
    row = next(r for b in x["balances"] if (b["region"], b["product"]) == ("P1", "GASOLINE") for r in b["rows"] if r["id"] == "days_supply")
    stocks = next(r for b in x["balances"] if (b["region"], b["product"]) == ("P1", "GASOLINE") for r in b["rows"] if r["id"] == "stocks_end")
    assert row["scenario"][0] == pytest.approx(stocks["scenario"][0] * 1000 / 3000, abs=1e-3) and row["change"][0] < 0


def test_a_response_with_a_size_of_its_own_still_tells_the_usual_one(market):
    ask = dict(type="imports", region="P1", product="DISTILLATE")
    plain, own = (O.lever_rows(run(market, LESS_IMPORTS, responses=[{**ask, "limit_kbd": size}]))[0] for size in (None, 33))
    assert plain["limit"] == plain["usual_limit"] == own["usual_limit"] > 0 and own["limit"] == 33
    off = O.lever_rows(run(market, LESS_IMPORTS, responses=[{**ask, "limit_kbd": 33, "enabled": False}]))[0]
    assert off["usual_limit"] == plain["usual_limit"] and off["volume"] == 0


def test_the_limits_say_that_barrel_gives_no_operating_instructions(market):
    x = O.build(market, run(market, OUTAGE))
    assert any("hypothetical" in t and "no instructions for operating or disrupting real sites" in t for t in x["limits"])


def test_what_would_fix_it_compares_the_need_with_the_room(market):
    fixes = O.build(market, N.run(market, scenario(CUT)))["fixes"]
    assert fixes["volume"] == pytest.approx(1.4) and fixes["rate"] == pytest.approx(1400 / 30)
    options = {o["type"]: o for o in fixes["options"]}
    assert options["imports"]["room"] == pytest.approx(150) and options["imports"]["enough"] and options["exports"]["room"] == pytest.approx(25) and not options["exports"]["enough"]
    assert options["receipts"]["partner"] == "P3" and options["receipts"]["room"] == pytest.approx(400) and options["runs"]["needed"] == pytest.approx(1400 / 30 / 0.30)


# ---------------------------------------------------------------------------
# Templates and comparison
# ---------------------------------------------------------------------------
def test_every_template_runs_and_closes(market, monkeypatch):
    K.install_process_model(monkeypatch)
    found = T.templates(market)
    assert {t.id for t in found} == {"refinery-outage", "receipts-cut", "unit-outages", "summer-demand", "hurricane", "cold-snap", "import-delay", "export-pull"}
    for t in found:
        assert t.reason is None and t.about and t.size and len(t.scenarios) == (2 if t.id == "unit-outages" else 1)
        for s in t.scenarios:
            if t.id == "cold-snap":                                                          # the made-up weather covers the Midwest only
                with pytest.raises(LookupError, match="cannot measure how cold changes demand"):
                    N.run(market, s, bands=False)
                continue
            assert N.run(market, s, bands=False).accounting.closes, t.id


def test_the_receipts_template_ends_exactly_1_4_million_barrels_lower(market):
    s = next(t for t in T.templates(market) if t.id == "receipts-cut").scenarios[0]
    r = N.run(market, s.model_copy(update={"responses": []}), bands=False)
    assert gap(r, "P1", "DISTILLATE")[-1] == pytest.approx(-1.4, abs=1e-12)
    helped = gap(N.run(market, s, bands=False), "P1", "DISTILLATE")                          # responses make the gap smaller, and close a part of what is left every day
    assert -1.4 < helped.min() < helped[-1] < 0 and (np.diff(helped[helped.argmin():]) >= 0).all() and helped[-1] > 0.2 * helped.min()     # about half of it in a month


def test_a_comparison_puts_scenarios_on_the_same_dates_and_measure(market):
    short, long = scenario(CUT, name="Short", horizon_days=60, responses=[]), scenario({**CUT, "days": 28}, name="Long", horizon_days=100, responses=[])
    x = C.compare(market, [short, long])
    assert x["focus"]["region"] == "P1" and x["focus"]["product"] == "DISTILLATE" and len(x["dates"]) == 101 and [s["letter"] for s in x["scenarios"]] == ["A", "B"]
    rows = {r["id"]: r for r in x["table"]}
    assert rows["gap"]["numbers"] == pytest.approx([-1.4, -2.8]) and rows["unmet"]["numbers"] == [0, 0] and rows["gap_date"]["dates"] == ["2025-07-24", "2025-08-07"]
    assert all(len(p["scenario"]) == 101 for s in x["scenarios"] for p in s["paths"]) and x["sentences"][0] == "East Coast distillate stocks fall further in B: 2.80 MMbbl below baseline. In A they fall 1.40 MMbbl below it."
    chosen = C.compare(market, [short, long], ScenarioFocus(region="P3", product="DISTILLATE"))
    assert next(r for r in chosen["table"] if r["id"] == "gap")["numbers"] == pytest.approx([1.4 * 800 / 850, 2.8 * 800 / 850])
    swapped = C.compare(market, [long, short])                                                # the same runs again, under other letters
    assert [(s["letter"], s["name"]) for s in swapped["scenarios"]] == [("A", "Long"), ("B", "Short")] and swapped["table"][0]["numbers"] == pytest.approx([-2.8, -1.4])
    with pytest.raises(ValueError, match="Choose 2 to 4 scenarios"):
        C.compare(market, [short])
    with pytest.raises(ValueError, match=r"B \(Broken\): Shock 1"):
        C.compare(market, [short, scenario({**CUT, "days": 999}, name="Broken")])


def test_a_comparison_shows_what_two_unit_outages_cost(market, monkeypatch):
    K.install_process_model(monkeypatch)
    x = C.compare(market, next(t for t in T.templates(market) if t.id == "unit-outages").scenarios)
    lost = {r["product"]: r["values"] for r in x["production"]}
    assert lost["GASOLINE_FIN"][0] > lost["GASOLINE_FIN"][1] and lost["DISTILLATE"][0] < lost["DISTILLATE"][1] and lost["JET"][0] < lost["JET"][1]


def test_fuels_cover_every_product_but_crude():
    assert set(FUELS) | {"CRUDE"} == set(CORE_PRODUCTS)
