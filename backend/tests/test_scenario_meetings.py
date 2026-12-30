"""Shocks that meet, at one refinery or at one flow, and what has nothing to do with a shock.

Each barrel can be lost once. The market is made up (see ``scenario_market.py``), so the answers can be worked out by hand.
The process model is a stand-in as well, except in the test marked ``data``.
"""

from __future__ import annotations

import sys
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import scenario_market as K
from test_scenario_engine import MORE_DEMAND, OUTAGE, gap, line, market, run, scenario  # noqa: F401

from barrel.scenario import engine as N
from barrel.scenario import evidence as E
from barrel.scenario import results as O
from barrel.scenario import reverse as V
from barrel.scenario.baseline import ModelPath, get_baseline
from barrel.scenario.responses import tank_rate
from barrel.scenario.shocks import FUELS, default_start, label_of

DAY = "2025-07-11"                                              # the usual first day of a shock in this market
PLANT = dict(type="refinery_outage", refinery_id="A1", start=DAY)                       # 300 kb/d on the Gulf Coast, which runs at 90%
STORM = dict(type="hurricane", region="P3", refinery_ids=["A1"], start=DAY, days=7, imports_pct=0, exports_pct=0, movements_pct=0, crude_output_pct=0)
UNIT = dict(type="unit_outage", refinery_id="A1", start=DAY)
FEED = 300 * 0.90                                               # kb/d of crude at the plant of these tests
ONCE = "More than one shock stops Test Bay on the same days. BARREL counts each lost barrel once."


@pytest.fixture
def plants(market, monkeypatch):  # noqa: F811
    """The made-up market with a process model whose alkylation unit lives on the cracker: with the cracker down, it has nothing left to lose."""
    K.install_process_model(monkeypatch)

    def model(plant, settings):
        out, down = K.run(plant, settings), lambda unit: 1 - settings.availability.get(unit, 1.0)
        out.products["GASOLINE"] -= 0.04 * out.balance["feed"] * max(down("ALKY") - down("FCC"), 0.0)
        return out

    monkeypatch.setattr(sys.modules["barrel.refining.process"], "run", model)
    return market


def lost(r: N.Run, product: str) -> float:
    """MMbbl of one product that Gulf Coast stocks are short of when the scenario ends."""
    return -float(gap(r, "P3", product)[-1])


# ---------------------------------------------------------------------------
# One refinery
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name, shocks, days", [
    ("the plant twice", [PLANT, PLANT], 14), ("two halves and a third", [{**PLANT, "share_pct": x} for x in (50, 50, 30)], 14), ("half of it, twice", [{**PLANT, "share_pct": 25}] * 2, 7),
    ("a second outage that starts later", [PLANT, {**PLANT, "start": "2025-07-21", "days": 20}], 30), ("a storm and a longer outage", [STORM, {**PLANT, "days": 60}], 60), ("a long outage and a storm", [{**PLANT, "days": 60}, STORM], 60),
])
def test_a_plant_that_is_down_cannot_stop_again(market, name, shocks, days):  # noqa: F811
    r = run(market, *shocks, responses=[])
    assert -lost(r, "CRUDE") == pytest.approx(FEED * days / 1000)                            # no more crude than the plant runs
    assert -line(r, "refinery_inputs", "P3", "CRUDE").min() == pytest.approx(FEED * (0.5 if name == "half of it, twice" else 1))
    for product, share in {"GASOLINE": 0.45, "DISTILLATE": 0.30, "JET": 0.10}.items():
        assert lost(r, product) == pytest.approx(FEED * days / 1000 * share), product
    assert ONCE in r.ctx.warnings and r.accounting.closes
    assert sum(x["crude"] for x in O.production_effects(r, O.shock_moves(r))) == pytest.approx(FEED * days / 1000)


def test_outages_that_do_not_meet_add_up_without_a_warning(market):  # noqa: F811
    r = run(market, PLANT, {**PLANT, "start": "2025-07-25", "days": 6}, {**PLANT, "refinery_id": None, "capacity_kbd": 300}, responses=[])
    assert -lost(r, "CRUDE") == pytest.approx(FEED * (14 + 6 + 14) / 1000) and not r.ctx.warnings            # a hypothetical plant is always another one


def test_units_of_one_plant_lose_what_the_model_loses_with_both_down(plants):
    alone, both = {}, run(plants, {**UNIT, "unit": "FCC"}, {**UNIT, "unit": "ALKY"}, responses=[])
    for unit in ("FCC", "ALKY"):
        alone[unit] = lost(run(plants, {**UNIT, "unit": unit}, responses=[]), "GASOLINE")
    assert alone == pytest.approx({"FCC": 0.15 * FEED * 14 / 1000, "ALKY": 0.04 * FEED * 14 / 1000})
    assert lost(both, "GASOLINE") == pytest.approx(alone["FCC"]) and ONCE in both.ctx.warnings                 # the cracker alone already takes what the alkylation unit makes
    assert [x["volume"] for e in O.production_effects(both, O.shock_moves(both)) for x in e["rows"] if x["product"] == "GASOLINE_FIN"] == pytest.approx([alone["FCC"], 0])
    # The alkylation unit goes down four days later and comes back six days after the cracker. Only those six days are its own.
    late = run(plants, {**UNIT, "unit": "FCC"}, {**UNIT, "unit": "ALKY", "start": "2025-07-15", "days": 16}, responses=[])
    assert lost(late, "GASOLINE") == pytest.approx((0.15 * 14 + 0.04 * 6) * FEED / 1000)
    assert lost(run(plants, {**UNIT, "available_pct": 50}, {**UNIT, "available_pct": 50}, responses=[]), "GASOLINE") == pytest.approx(alone["FCC"])     # two halves of one unit
    # Two hypothetical plants share nothing.
    apart = run(plants, *({"type": "unit_outage", "region": "P3", "capacity_kbd": 300, "unit": u} for u in ("FCC", "ALKY")), responses=[])
    assert lost(apart, "GASOLINE") == pytest.approx(sum(alone.values())) and not apart.ctx.warnings


@pytest.mark.parametrize("first, second", [(PLANT, UNIT), (UNIT, PLANT)])
def test_a_plant_that_stands_still_has_no_units_left_to_lose(plants, first, second):
    r = run(plants, first, second, responses=[])
    assert lost(r, "GASOLINE") == pytest.approx(0.45 * FEED * 14 / 1000) and lost(r, "DISTILLATE") == pytest.approx(0.30 * FEED * 14 / 1000)
    half = run(plants, {**PLANT, "share_pct": 50}, UNIT, responses=[])
    assert lost(half, "GASOLINE") == pytest.approx((0.5 * 0.45 + 0.5 * 0.15) * FEED * 14 / 1000)               # the cracker of the half that still runs


def test_a_scenario_stops_up_to_four_units_of_one_plant(plants, monkeypatch):
    monkeypatch.setitem(K.UNIT_LOSS, "COKER", {"DISTILLATE": -3.0})
    monkeypatch.setitem(K.UNIT_LOSS, "VDU", {"DISTILLATE": -5.0})
    units = [{**UNIT, "unit": u} for u in ("FCC", "HCU", "COKER", "VDU")]
    assert lost(run(plants, *units, responses=[]), "DISTILLATE") == pytest.approx((0.02 + 0.08 + 0.03 + 0.05) * FEED * 14 / 1000)
    with pytest.raises(ValueError, match="up to 4 units of one refinery. For more, stop the whole plant"):
        run(plants, *units, {**UNIT, "unit": "ALKY"})


@pytest.mark.data
def test_real_units_that_are_down_together_match_the_process_model(repo):
    from barrel.refining import process

    plant = max((p for p in process.sites(repo).values() if min(p.capacity[u] for u in ("FCC", "ALKY", "REFORMER", "HDT_NAPHTHA")) > 0), key=lambda p: p.calendar_kbd)
    first = default_start(get_baseline(repo))
    for units in (("FCC", "ALKY"), ("REFORMER", "HDT_NAPHTHA"), ("FCC", "ALKY", "REFORMER")):
        r = run(repo, *(dict(type="unit_outage", refinery_id=plant.id, unit=u, days=10, start=str(first)) for u in units), responses=[])
        rate = r.ctx.book.items[f"utilization.{plant.padd}"].central / 100
        before, after = (process.run(plant, process.Settings(rate, None, down)).products for down in ({}, dict.fromkeys(units, 0.0)))
        for p in FUELS:
            assert gap(r, plant.padd, p)[10] == pytest.approx((after[p] - before[p]) * 10 / 1000, abs=1e-9), (units, p)


# ---------------------------------------------------------------------------
# What a chosen refinery can lose
# ---------------------------------------------------------------------------
def test_a_closed_or_idle_refinery_has_nothing_to_lose(make_repo, monkeypatch):
    K.install_process_model(monkeypatch)
    monkeypatch.setattr(sys.modules["barrel.refining.process"], "closures", lambda repo: {"A3": {"date": "2025-03"}}, raising=False)
    repo = make_repo(K.series())
    monkeypatch.setattr("barrel.scenario.baseline.model_stamp", lambda: ())
    listed = K.refineries().assign(cdu_idle_bcd=[300_000.0, 0.0, 0.0])
    repo.store.tables |= {"refineries": listed, "degree_days": K.degree_days()}
    for id, words in {"A1": "EIA lists Test Bay as idle on 1 January 2025, so it has no crude runs to lose", "A3": "Test Point has been shut since March 2025, so it has no crude runs to lose"}.items():
        for shock in (dict(type="refinery_outage", refinery_id=id), dict(type="unit_outage", refinery_id=id), {**STORM, "refinery_ids": [id]}):
            with pytest.raises(LookupError, match=words):
                run(repo, shock)


def test_a_past_view_says_that_the_list_of_units_is_newer(plants):
    unit = dict(type="unit_outage", region="P3", capacity_kbd=300)
    old, new = (N.run(view, scenario(unit, responses=[]), bands=False).ctx.warnings for view in (plants.view("2024-03-05"), plants.view("2025-07-02")))
    assert any("EIA's list of 1 January 2025. EIA published it on 20 June 2025, after the date of this view" in w for w in old) and not new


def test_a_unit_answers_to_the_names_that_barrel_shows(plants):
    for id, name in E.UNIT_NAMES.items():
        assert E.unit_id(name) == E.unit_id(name.upper()) == E.unit_id(id) == id
    with pytest.raises(ValueError, match="knows no process unit called 'whatsit'. Choose one of these: catalytic cracker, hydrocracker"):
        run(plants, {**UNIT, "unit": "whatsit"})
    with pytest.raises(LookupError, match="may not have an isomerization unit"):
        run(plants, {**UNIT, "unit": "ISOM"})


@pytest.mark.parametrize("delay, words", [(7, "With no response, the gap would reach 0.07 MMbbl."), (14, "With no response, the gap would be just as large, because responses take time to start.")])
def test_a_small_gap_is_just_as_large_only_if_its_figure_is(market, delay, words):  # noqa: F811
    """5 kb/d less for 14 days. Help after a week halves the gap, from 0.07 to 0.04 MMbbl. Help after two weeks comes too late."""
    help_ = dict(type="exports", region="P1", product="DISTILLATE", delay_days=delay, ramp_days=0, limit_kbd=40)
    x = O.build(market, run(market, dict(type="import_cut", region="P1", product="DISTILLATE", size=5, days=14), responses=[help_]))
    assert any(s.startswith(words) for s in x["sentences"]), [x["headline"], *x["sentences"]]


def test_a_unit_has_the_same_name_as_on_the_refinery_screens():
    from barrel.refining.process import UNITS

    assert E.UNIT_NAMES == {id: name[0].lower() + name[1:] for id, name in UNITS.items()} and E.unit_id("jet fuel hydrotreater") == "HDT_KERO"


def test_a_saved_shock_is_named_by_the_region_of_its_refinery(market):  # noqa: F811
    label = lambda shock: label_of(market, scenario(shock).shocks[0], [])
    assert label(dict(type="refinery_outage", refinery_id="A3")) == "East Coast refinery outage"                # the form leaves the region at its first value, the Gulf Coast
    assert label(dict(type="refinery_outage", refinery_id="gone")) == "Gulf Coast refinery outage"              # and a refinery that left the list does not break the list of scenarios
    assert label({**UNIT, "capacity_kbd": 500}) == "Gulf Coast catalytic cracker outage"                        # the plant brings its own size


# ---------------------------------------------------------------------------
# What a unit outage shows
# ---------------------------------------------------------------------------
def test_a_unit_outage_uses_the_whole_range_of_utilization(plants):
    ask = lambda **kw: scenario(dict(type="unit_outage", region="P3", capacity_kbd=300), responses=[], **kw)
    x = O.build(plants, N.run(plants, ask()))
    rate = next(a for a in x["assumptions"] if a["id"] == "utilization.P3")
    row = next(y for y in x["sensitivity"]["rows"] if y["id"] == "utilization.P3")
    base = -0.15 * FEED * 14 / 1000
    assert rate["in_band"] and (rate["low"], rate["central"], rate["high"]) == pytest.approx((88, 90, 92)) and x["sensitivity"]["base"] == pytest.approx(base)
    assert (row["low"]["result"], row["high"]["result"]) == pytest.approx((base * 88 / 90, base * 92 / 90))
    # With the process model's own range closed, utilization alone still gives the change a band.
    y = O.build(plants, N.run(plants, ask(overrides=[{"id": "shock.s1.process", "low": 1, "central": 1, "high": 1}])))
    cell = next(c for c in y["cells"] if (c["region"], c["product"]) == ("P3", "GASOLINE"))
    assert base * 92 / 90 < cell["gap_low"] < cell["gap"] < cell["gap_high"] < base * 88 / 90


def test_the_table_of_a_unit_outage_shows_what_the_run_used(plants, monkeypatch):
    unit = dict(type="unit_outage", region="P3", capacity_kbd=300, unit="FCC")
    changed = run(plants, unit, responses=[], overrides=[{"id": "shock.s1.process", "central": 1.5}])
    entry, = O.production_effects(changed, O.shock_moves(changed))
    rows = {x["product"]: x for x in entry["rows"]}
    assert rows["GASOLINE_FIN"]["rate"] == pytest.approx(1.5 * 0.15 * FEED) and rows["GASOLINE_FIN"]["volume"] == pytest.approx(lost(changed, "GASOLINE"))
    assert all(x["volume"] * 1000 == pytest.approx(14 * x["rate"]) for x in entry["rows"])                      # 14 days at that rate, for every product
    # A plant that is larger than its region: the table stops where the region does.
    monkeypatch.setitem(K.UNIT_LOSS, "FCC", {"GASOLINE": -45.0, "DISTILLATE": -30.0, "JET": -10.0})
    big = run(plants, {**unit, "region": "P4", "capacity_kbd": 2000}, responses=[])
    entry, = O.production_effects(big, O.shock_moves(big))
    made = {p: big.base.flow("refinery_production", 1)[0, 3, i] for i, p in enumerate(FUELS)}
    assert {x["product"]: x["rate"] for x in entry["rows"]} == pytest.approx({E.YIELD_OF[p]: min(share * 1800, made[p]) for p, share in {"GASOLINE": 0.45, "DISTILLATE": 0.30, "JET": 0.10}.items()})
    half = run(plants, {**unit, "available_pct": 40}, responses=[])
    assert "with 40% of the catalytic cracker at work" in O.production_effects(half, O.shock_moves(half))[0]["note"]


def test_the_sentence_counts_every_unit_outage(plants):
    one, two = {**UNIT, "unit": "FCC", "days": 20}, {**UNIT, "unit": "HCU", "start": "2025-08-11", "days": 20}
    x = O.build(plants, run(plants, one, two, responses=[]))
    assert "The process model puts the loss at 0.92 MMbbl of gasoline, 0.54 MMbbl of distillate and 0.22 MMbbl of jet fuel." in x["sentences"][0], x["sentences"]
    y = O.build(plants, run(plants, OUTAGE, one, responses=[]))
    assert "Gulf Coast refineries run 3.78 MMbbl less crude" in y["sentences"][0] and "the loss from the unit outage at 0.81 MMbbl of gasoline" in y["sentences"][0], y["sentences"]


# ---------------------------------------------------------------------------
# One flow
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("turned", [False, True])
def test_cargoes_that_are_lost_cannot_also_arrive_late(market, turned):  # noqa: F811
    """East Coast gasoline imports are 500 kb/d. A cut takes 30% of them, and all cargoes are late: 150 kb/d are lost and the other 350 kb/d arrive later."""
    cut, late = dict(type="import_cut", region="P1", product="GASOLINE", size=30, unit="%", days=14), dict(type="import_delay", region="P1", product="GASOLINE", days=14, delay_days=10)
    r = run(market, *((late, cut) if turned else (cut, late)), responses=[])
    change, end = line(r, "imports", "P1", "GASOLINE"), gap(r, "P1", "GASOLINE")
    assert change[:10] == pytest.approx(-500) and change[14:24] == pytest.approx(350) and end[-1] == pytest.approx(-0.30 * 500 * 14 / 1000)
    assert r.ctx.warnings == ["The shocks would delay 500 kb/d of East Coast gasoline imports, but only 350 kb/d is there to delay. BARREL stops the delay there."]


def test_a_sum_of_regions_says_that_it_can_differ_from_the_national_forecast(market):  # noqa: F811
    r = run(market, MORE_DEMAND, responses=[])
    us = O.views(market, r)["US", "GASOLINE"]
    r.whole = replace(r.whole, models={("P1", "GASOLINE"): ModelPath("a model", "1", [1], [60.0], [1.0], {})})
    assert "The United States is the sum of the five regions." in (words := O.baseline_note(r, us)["method"]) and "can differ from the forecast for the whole country" in words


def test_a_part_day_of_an_overlap_counts_as_a_part(market):  # noqa: F811
    """With 11.2 days in place of 14, the twelfth day is a fifth of a day. Two such outages of one plant still take each barrel once, while the parts of a day add up."""
    own = [{"id": f"shock.{s}.days", "central": 11.2} for s in ("s1", "s2")]
    r = run(market, PLANT, PLANT, responses=[], overrides=own)
    cut = -line(r, "refinery_inputs", "P3", "CRUDE")
    assert cut[:11] == pytest.approx(FEED) and cut[11] == pytest.approx(0.4 * FEED) and cut[12:] == pytest.approx(0)


def test_an_outage_moves_no_barrel_before_its_first_day(plants):
    r = run(plants, {**UNIT, "start": "2025-08-01"}, {**PLANT, "start": "2025-07-20", "days": 5}, responses=[])
    cut = line(r, "refinery_production", "P3", "GASOLINE")
    first = (pd.Timestamp("2025-08-01") - pd.Timestamp("2025-07-20")).days
    assert cut[:5] == pytest.approx(-0.45 * FEED) and np.abs(cut[5:first]).max() == 0 and cut[first : first + 14] == pytest.approx(-0.15 * FEED)


# ---------------------------------------------------------------------------
# What has nothing to do with a shock changes nothing
# ---------------------------------------------------------------------------
@pytest.fixture
def seasonal(make_repo, monkeypatch):
    """Yields that rise through the year, and imports and exports that follow the seasons."""
    def change(key, s):
        if key[1] == "yield_pct" and key[2] == "GASOLINE_FIN":
            return s + 0.5 * (s.index.month - 6)
        return s * (1 + 0.3 * np.cos(2 * np.pi * s.index.month / 12)) if key[1] in {"imports", "exports"} else s

    return K.market(make_repo, monkeypatch, "seasonal", change)


def test_yields_come_from_the_months_of_the_refinery_loss(seasonal):
    """45% on average, and half a point more in July than in June. No other shock and no horizon may move that."""
    alone = run(seasonal, OUTAGE, responses=[])
    assert alone.ctx.book.items["yield.P3.GASOLINE"].central == pytest.approx(45.5)
    long = dict(type="demand_change", region="P5", product="JET", size=1, unit="kb/d", days=100)
    slow = {**OUTAGE, "recovery": "linear", "recovery_days": 60}                             # to 22 September
    for a, b in ((alone, run(seasonal, OUTAGE, long, responses=[])), (run(seasonal, slow, responses=[], horizon_days=28), run(seasonal, slow, responses=[], horizon_days=200))):
        n = min(a.days, b.days) + 1
        assert gap(a, "P3", "GASOLINE")[:n] == pytest.approx(gap(b, "P3", "GASOLINE")[:n], abs=1e-12) and gap(a, "P3", "GASOLINE")[n - 1] < -1
    assert b.ctx.book.items["yield.P3.GASOLINE"].central == pytest.approx(46.0) and "July to September" in b.ctx.book.items["yield.P3.GASOLINE"].basis


def test_a_changed_length_does_not_move_the_months_behind_the_yields(seasonal):
    """The ranking tests a recovery of 6 days alone, and so does a user who enters 6. Without recovery days in August, the yields would come from July only."""
    slow = {**OUTAGE, "recovery": "linear", "recovery_days": 12}                             # to 5 August
    x = O.build(seasonal, N.run(seasonal, scenario(slow, responses=[])))
    row = next(y for y in x["sensitivity"]["rows"] if y["id"] == "shock.s1.recovery_days")
    own = run(seasonal, slow, responses=[], overrides=[{"id": "shock.s1.recovery_days", "central": 6}])
    assert x["sensitivity"]["region"] == "P3" and row["low"]["result"] == pytest.approx(gap(own, "P3", x["sensitivity"]["product"]).min(), abs=1e-9)
    assert own.ctx.book.items["yield.P3.GASOLINE"].central == pytest.approx(45.75)           # July and August


@pytest.mark.parametrize("shocks", [[dict(type="import_cut", region="P1", product="DISTILLATE", size=100, days=14)], [{**OUTAGE, "recovery": "gradual", "recovery_days": 30}],
                                    [dict(type="export_change", region="P3", product="DISTILLATE", size=300, days=30), MORE_DEMAND]])
def test_showing_more_days_changes_none_of_the_first_ones(seasonal, shocks):
    """The horizon says how many days to show. The responses that BARREL suggests, and their sizes, stay the same."""
    short, long = (run(seasonal, *shocks, share_loss=True, horizon_days=h) for h in (100, 300))
    sizes = [{i: a.central for i, a in r.ctx.book.items.items() if i.startswith("response.")} for r in (short, long)]
    assert sizes[0] == sizes[1] and len(sizes[0]) >= 6
    for (r, p), i in short.main.ledger.cells.items():
        assert short.main.gap[:, i, 0] == pytest.approx(long.main.gap[: short.days + 1, long.main.ledger.cells[r, p], 0], abs=1e-12)


def test_a_route_that_opens_later_in_the_year_joins_the_scenario(make_repo, monkeypatch):
    """The Gulf Coast ships no gasoline to the West Coast from June to October. A scenario that shows November follows the West Coast as well, and has a floor for it."""
    summer = lambda key, s: s.where(~s.index.month.isin(range(6, 11)), 0.0) if key[1].startswith("move_") and key[2].startswith("GASOLINE") and key[3:] == ("P5", "P3") else s
    repo = K.market(make_repo, monkeypatch, "no summer route to the West Coast", summer)
    long = {**OUTAGE, "recovery": "linear", "recovery_days": 30}
    for days, there in ((90, False), (240, True)):
        r = run(repo, long, share_loss=True, horizon_days=days)
        assert ("floor.P5.GASOLINE" in r.ctx.book.items) == there and r.accounting.closes and O.build(repo, r)["headline"]


def test_a_loss_with_no_named_source_falls_on_what_is_left(market):  # noqa: F811
    """All 150 kb/d of imports are gone already. Another 100 kb/d then comes out of 300 kb/d of production and 850 kb/d of receipts."""
    none = dict(type="import_cut", region="P1", product="DISTILLATE", size=100, unit="%", days=30, start=DAY)
    loss = dict(type="supply_change", region="P1", product="DISTILLATE", size=-100, days=30, start=DAY)
    for shocks in ((none, loss), (loss, none)):
        r = run(market, *shocks, responses=[])
        assert gap(r, "P1", "DISTILLATE")[30] == pytest.approx(-250 * 30 / 1000) and not r.ctx.warnings and r.accounting.closes
        assert line(r, "refinery_production", "P1", "DISTILLATE")[0] == pytest.approx(-100 * 300 / 1150) and line(r, "net_receipts", "P1", "DISTILLATE")[0] == pytest.approx(-100 * 850 / 1150)
    outage = dict(type="refinery_outage", region="P1", capacity_kbd=900, days=30, start=DAY)                    # 810 kb/d of 800: every plant stops
    both = run(market, outage, loss, responses=[])
    made = 0.30 * 800
    assert line(both, "refinery_production", "P1", "DISTILLATE")[0] == pytest.approx(-made - 100 * (300 - made) / (300 - made + 150 + 850))
    # Backwards: the answer is what the region can still lose, and the equation gives it.
    x = V.solve(market, V.ReverseQuestion.model_validate(dict(question="loss", target="level", value=22, scenario={"name": "No imports", "shocks": [none]})))
    d = x["deciding"]
    assert (x["status"], x["method"]) == ("solved", "equation") and x["answer"]["value"] == pytest.approx((d["stocks"] - 22) * 1000 / d["days"]) and x["check"]["agrees"]


@pytest.fixture
def falling(make_repo, monkeypatch):
    """East Coast distillate stocks lose almost half from June to March in every year since 2016. This June they are 2 MMbbl lower than usual, so next spring the baseline goes below the lowest level on record."""
    def change(key, s):
        if key != ("W", "stocks_end", "DISTILLATE", "P1"):
            return s
        season = 1 - 0.45 * np.clip((s.index.dayofyear.to_numpy() - 150) % 365 / 270, 0, 1)
        return s * np.where(s.index >= "2016-05-30", season, 1.0) - 2.0 * (s.index >= "2025-06-01")

    return K.market(make_repo, monkeypatch, "falling", change)


def test_the_floor_and_the_help_do_not_depend_on_the_days_shown(falling):
    base = get_baseline(falling)
    path, record = base.stocks[:, 0, 1], base.floor[0, 1]
    assert path[:180].min() > record + 0.5 and path.min() < record - 1.5                     # the low point comes after the first 180 days
    assert base.still_to_fall[:, 0, 1] == pytest.approx(path - np.minimum.accumulate(path[::-1])[::-1]) and base.still_to_fall[-1].max() == 0
    need = dict(type="supply_change", region="P1", product="DISTILLATE", size=-150, days=90)
    ship = dict(type="receipts", region="P2", product="DISTILLATE", partner="P1", delay_days=0, ramp_days=0, limit_kbd=300)
    for shocks, responses in (([need], []), ([dict(type="demand_change", region="P2", product="DISTILLATE", size=200, unit="kb/d", days=60)], [ship])):
        a, b, c = (run(falling, *shocks, responses=responses, horizon_days=h) for h in (120, 180, 364))
        for r in (a, b):
            for (region, p), i in r.main.ledger.cells.items():
                assert r.main.gap[:, i] == pytest.approx(c.main.gap[: r.days + 1, c.main.ledger.cells[region, p]], abs=1e-9), (region, p)
        assert a.accounting.closes and c.accounting.closes
        if responses:                                                                       # stocks that will fall below the record leave nothing to give away until they have passed that low point
            assert not b.main.helped["r1"].any() and c.main.helped["r1"][:, 0].sum() > 0 and not c.main.unmet[:, c.main.ledger.cells[0, 1]].any()
        else:
            assert (path[a.offset :] + gap(c, "P1", "DISTILLATE"))[: a.days + 1].min() == pytest.approx(record)


def test_a_helper_keeps_enough_for_its_own_low_point(market):  # noqa: F811
    """East Coast distillate stocks are lowest next July. What the Midwest takes in summer must leave them at the record low then, and not below."""
    ship = dict(type="receipts", region="P2", product="DISTILLATE", partner="P1", delay_days=0, ramp_days=0, limit_kbd=500)
    r = run(market, dict(type="demand_change", region="P2", product="DISTILLATE", size=400, unit="kb/d", days=60), responses=[ship], horizon_days=364)
    i, stocks = r.main.ledger.cells[0, 1], r.base.stocks[: r.days + 1, 0, 1] + gap(r, "P1", "DISTILLATE")
    assert r.main.helped["r1"][:, 0].sum() > 8000 and not r.main.unmet[:, i].any() and stocks.min() == pytest.approx(r.base.floor[0, 1], abs=1e-6)


def test_what_barrel_suggests_does_not_depend_on_the_days_shown(make_repo, monkeypatch):
    """The East Coast runs dry after 44 days, which a scenario of 50 days does not show. It then has no choice but to ship less to the Midwest, so BARREL switches that on in both."""
    once_less = lambda key, s: s.where(s.index != "2023-03-31", 0.2 * s) if key[1].startswith("move_") and key[2:] == ("DISTILLATE", "P2", "P1") else s
    repo = K.market(make_repo, monkeypatch, "less to the Midwest", once_less)
    short, long = (run(repo, dict(type="supply_change", region="P1", product="DISTILLATE", size=-250, days=150), horizon_days=h) for h in (50, 240))
    seen = [{x.id: x.enabled for x in r.responses} for r in (short, long)]
    assert not short.main.unmet[:, short.main.ledger.cells[0, 1], 1].any() and long.main.unmet[:, long.main.ledger.cells[0, 1], 1].any()
    assert seen[0] == seen[1] and seen[0]["ship-less-p1-distillate"]


def test_barrel_suggests_no_helper_without_barrels_to_spare(make_repo, monkeypatch):
    """Gulf Coast distillate stocks sit at the lowest level on record, so BARREL looks to the next region that sends barrels to the Midwest."""
    empty = K.market(make_repo, monkeypatch, "empty Gulf Coast", lambda key, s: s.where(s.index < "2024-06-01", s.min()) if key == ("W", "stocks_end", "DISTILLATE", "P3") else s)
    base = get_baseline(empty)
    senders = lambda repo: [x.partner for x in run(repo, dict(type="demand_change", region="P2", product="DISTILLATE", size=200, unit="kb/d", days=30)).responses if x.type == "receipts" and x.id.startswith("receipts")]
    assert tank_rate(base, "P3", "DISTILLATE") == 0 < tank_rate(base, "P1", "DISTILLATE")
    assert senders(empty) == ["P1"] and senders(K.market(make_repo, monkeypatch)) == ["P3"]
