"""The refinery process model: its reference runs, its balances, its limits, and what an outage does.

Expected values come from the process file itself, because people still check it against its sources.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import replace

import pandas as pd
import pytest
from refining_data import SITES, small_repo

from barrel.config import get_settings
from barrel.core.units import BARRELS_PER_TONNE
from barrel.refining import process as P
from barrel.refining.process import Plant, Settings, run

RAW = json.loads((get_settings().reference_dir / "refining_process.json").read_text(encoding="utf-8"))
REFERENCE, OUTAGES = RAW["outages"]["reference_runs"], RAW["outages"]
TYPES, CRUDES = tuple(P.library().types), tuple(P.library().crudes)
CLOSE = 0.02                    # barrels per 100 barrels of crude. The file rounds to two digits

near = lambda x, **kw: pytest.approx(x, **{"abs": 1e-9, "rel": 1e-9, **kw})


def reference_case(row: dict) -> tuple[Plant, dict[str, float]]:
    """The plant and the settings of a reference run."""
    bought = RAW["blending"]["purchased_feeds_us_2025"]
    own = {f"buy.{f}": bought[f]["mid"] for f in ("heavy_gasoils", "isobutane", "normal_butane", "natural_gasoline")} if row["purchases"] else {"outage_purchases": 0.0}
    return Plant.of_type(row["archetype"]), own


def per_100(r: P.Result) -> dict[str, float]:
    """Products by the names of the reference runs, in barrels per 100 barrels of normal crude."""
    k = 100 / (r.utilization * r.plant.calendar_kbd)
    out = {p: x * k for p, x in r.products.items()}
    return out | {"REFINERY_FUEL": r.balance.losses * k, "HIGH_SULFUR_DISTILLATE": r.high_sulfur * k, "DISTILLATE": out["DISTILLATE"] - r.high_sulfur * k}


def closes(r: P.Result) -> bool:
    return abs(r.balance.residual) <= 1e-9 * max(1.0, r.balance.feed) and min(s.kbd for s in r.streams) >= -1e-9


# ---------------------------------------------------------------------------
# The reference runs of the process file
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("row", REFERENCE["base"], ids=lambda b: f"{b['archetype']}-{b['crude']}")
def test_a_normal_run_gives_the_reference_yields(row):
    plant, own = reference_case(row)
    r = run(plant, Settings(crude=row["crude"], overrides=own))
    made, k = per_100(r), 100 / r.balance.feed
    assert {p: made[p] for p in row["products"]} == pytest.approx(row["products"], abs=CLOSE)
    assert {u: r.unit(u).charge * k for u in row["unit_feeds"]} == pytest.approx(row["unit_feeds"], abs=CLOSE)
    assert r.balance.gain * k == pytest.approx(row["processing_gain"], abs=CLOSE) and r.octane == pytest.approx(row["average_octane"], abs=0.05) and closes(r)


@pytest.mark.parametrize("unit", REFERENCE["outages"])
def test_an_outage_gives_the_reference_yields(unit):
    for row in REFERENCE["outages"][unit]:
        plant, own = reference_case(row)
        r = run(plant, Settings(crude=row["crude"], overrides=own, availability={unit: 0.5 if unit == "CDU" else 0.0}))
        made = per_100(r)
        assert {p: made[p] for p in row["products_outage"]} == pytest.approx(row["products_outage"], abs=CLOSE), row["archetype"]
        assert 100 * r.balance.feed / (r.utilization * plant.calendar_kbd) == pytest.approx(row["crude_run_outage"], abs=CLOSE) and closes(r)


@pytest.mark.parametrize("row", OUTAGES["fcc_against_hydrocracker"]["cases"], ids=lambda q: f"{q['archetype']}-{q['crude']}-{q['crude_run_cut']}")
def test_a_cracker_costs_gasoline_and_a_hydrocracker_costs_diesel_and_jet(row):
    """Both lose one barrel of feed, and the plant cuts the same crude. Without the same cut, the comparison says little."""
    plant, own = reference_case(row)
    base, lost = run(plant, Settings(crude=row["crude"], overrides=own)), {}
    for u in ("FCC", "HCU"):
        r = run(plant, Settings(crude=row["crude"], overrides={**own, f"crude_cut.{u}": row["crude_run_cut"]}, availability={u: 0.0}))
        change = {p: (r.products[p] - base.products[p]) / base.unit(u).charge for p in P.PRODUCTS}
        lost[u] = {"gasoline": change["GASOLINE"], "jet_and_distillate": change["JET"] + change["DISTILLATE"]}
        assert lost[u] == pytest.approx(row[u], abs=CLOSE)
    assert lost["FCC"]["gasoline"] < lost["HCU"]["gasoline"] and lost["HCU"]["jet_and_distillate"] < lost["FCC"]["jet_and_distillate"]


# ---------------------------------------------------------------------------
# Balances
# ---------------------------------------------------------------------------
RUNS = {"usual": {}, "slow": {"utilization": 0.6}, "no cracker": {"availability": {"FCC": 0.0}}, "half a crude unit": {"availability": {"CDU": 0.5}}, "no hydrogen": {"availability": {"REFORMER": 0.0}},
        "two units out": {"availability": {"HCU": 0.0, "COKER": 0.2}}, "loss": {"overrides": {"gain.extra": -2.0}}}


@pytest.mark.parametrize("given", RUNS.values(), ids=RUNS)
@pytest.mark.parametrize("type_id", TYPES)
def test_every_barrel_is_accounted_for(type_id, given):
    """What goes into each unit, junction and tank comes out again, with the gain that the unit makes."""
    plant = Plant.of_type(type_id, 250.0)
    for crude in ("light_sweet", "us_average_2025", "heavy_canadian"):
        r = run(plant, Settings(**{"utilization": 0.93, "crude": crude, **given}))
        assert closes(r) and sum(x.kbd for x in r.streams if x.source == "CRUDE") == near(r.balance.feed)
        for node, (_, kind, _, _) in P.NODES.items():
            into, out = (sum(s.kbd for s in r.streams if end(s) == node) for end in (lambda s: s.target, lambda s: s.source))
            if kind == "unit":
                assert out == near(into + r.unit(node).gain, abs=1e-6), node
            elif kind == "junction":
                assert out == near(into, abs=1e-6), node
            elif kind == "product":
                assert into == near(r.products[node]) and out == 0
        assert sum(r.purchased.values()) == near(sum(s.kbd for s in r.streams if s.source == "MARKET"), abs=1e-6)


#: Barrels per metric tonne of what the unit table does not list: EIA's factors for asphalt and coke, propane and butane, light naphtha, cracker feed, and gas at EIA's fuel oil equivalent.
MORE_PER_TONNE = {"LPG": 11.4, "PETCHEM_NAPHTHA": 8.9, "ASPHALT": 6.06, "COKE": 5.51, "GASOIL_SALES": 6.9, "OTHER": 6.6}


@pytest.mark.parametrize("crude", ["light_sweet", "us_average_2025", "medium_sour", "heavy_canadian"])
@pytest.mark.parametrize("type_id", TYPES)
def test_weight_in_is_close_to_weight_out(type_id, crude):
    """Volumes may grow in a refinery, weight may not. Typical densities bring the two within 4%, and within 5% after a shift, because oil that changes its product keeps its own density."""
    plant, density = Plant.of_type(type_id), 141.5 / (131.5 + P.library().crudes[crude]["api_gravity"]["mid"])
    for own in ({}, P.shifted(plant, 1.0, crude), P.shifted(plant, -1.0, crude), {"most.FCC": 40.0, "most.COKER": 40.0}):         # also with the most diesel, the most gasoline, and units held back
        r = run(plant, Settings(crude=crude, overrides=own))
        into = r.balance.feed * 0.158987 * density + sum(r.purchased[f] / x for f, x in (("isobutane", 11.2), ("normal_butane", 10.8), ("heavy_gasoils", 6.9), ("natural_gasoline", 9.5)))
        out = sum(x / {**BARRELS_PER_TONNE, **MORE_PER_TONNE}[p] for p, x in r.products.items()) + r.balance.losses / 6.9
        assert out / into == pytest.approx(1.0, abs=0.05 if own else 0.04), own


def test_each_yield_set_keeps_its_weight():
    sets = [(u["id"], m) for u in RAW["units"] for m in u["modes"] if m.get("weight_balance_pct")]
    assert len(sets) >= 15 and all(97 <= m["weight_balance_pct"] <= 104 for _, m in sets)


def test_the_streams_never_change_their_order():
    """The flow diagram is drawn again on each move of a slider, so a line must not jump to another place."""
    ids = [s.id for s in run(Plant.of_type("complex")).streams]
    assert len(ids) == len(set(ids)) > 100
    for given in (Settings(availability={"FCC": 0.0}), Settings(0.5, "light_sweet"), Settings(availability={"CDU": 0.0}), Settings(overrides=P.shifted(Plant.of_type("complex"), 1.0))):
        for t in TYPES:
            r = run(Plant.of_type(t), given)
            assert [s.id for s in r.streams] == ids and [u.id for u in r.units] == list(P.UNITS) and list(r.products) == list(P.PRODUCTS)
    assert all(s.source in P.NODES and s.target in P.NODES and s.material in P.MATERIALS for s in r.streams)
    places = [(column, row) for _, _, column, row in P.NODES.values()]
    assert len(places) == len(set(places))


# ---------------------------------------------------------------------------
# What moves the products
# ---------------------------------------------------------------------------
def test_less_crude_makes_less_product_through_the_yields():
    """The units slow down with the crude unit, so each product falls by its yield times the lost crude.

    Two hydrotreaters are full at the higher rate and less so at the lower one. That moves a yield by up to 0.2% of crude."""
    plant = Plant.of_type("conversion", 200.0)
    high, low = run(plant, Settings(0.80)), run(plant, Settings(0.60))
    assert low.balance.feed - high.balance.feed == near(-40.0) and sum(low.products.values()) < 0.76 * sum(high.products.values())
    for p, x in high.products.items():
        assert low.products[p] - x == near(-40.0 * x / high.balance.feed, abs=0.002 * high.balance.feed), p


def test_a_yield_is_a_setting_with_an_effect():
    plant = Plant.of_type("conversion", 100.0)
    usual, yields = run(plant), {k: p.value for k, p in P.parameters(plant).items() if k.startswith("yield.FCC.")}
    less = run(plant, Settings(overrides={"yield.FCC.fcc_gasoline": yields["yield.FCC.fcc_gasoline"] - 5}))
    lost = usual.unit("FCC").charge * 0.05
    assert less.products["GASOLINE"] < usual.products["GASOLINE"] - 0.5 * lost and closes(less)
    assert sum(less.products.values()) + less.balance.losses == near(sum(usual.products.values()) + usual.balance.losses, abs=0.15 * lost)         # the other yields take the difference


@pytest.mark.parametrize("own, message", [
    ({"yield.FCC.fcc_gasoline": 140.0}, "cannot be more than"), ({"cut.diesel": 70.0, "cut.kerosene": 40.0}, "cannot be more than"), ({"cut.diesel": -1.0}, "must not be negative"), ({"load.FCC": 140.0}, "above 100%"),
    ({"gain.extra": 30.0}, "between -20% and 20%"), ({"reformate_octane": 80.0}, "between 90 and 100"), ({"colour": 1.0}, "no setting called colour"), ({"cut.diesel": float("nan")}, "must not be negative")])
def test_impossible_settings_are_refused_with_a_reason(own, message):
    with pytest.raises(ValueError, match=message):
        run(Plant.of_type("complex"), Settings(overrides=own))


@pytest.mark.parametrize("given, message", [
    (Settings(1.3), "at most 120%"), (Settings(0.0), "above 0%"), (Settings(crude="tea"), "no crude called tea"), (Settings(availability={"KETTLE": 0.0}), "no unit called KETTLE"), (Settings(availability={"FCC": -0.1}), "between 0% and 100%")])
def test_impossible_runs_are_refused_with_a_reason(given, message):
    with pytest.raises(ValueError, match=message):
        run(Plant.of_type("complex"), given)


def test_a_value_outside_its_published_range_is_named():
    plant = Plant.of_type("complex")
    known = P.parameters(plant)["jet_share"]
    assert run(plant, Settings(overrides={"jet_share": known.high + 5})).outside == ("jet_share",)
    assert run(plant, Settings(overrides={"jet_share": known.value, "most.FCC": 10.0})).outside == ()         # a user may hold a unit back as far as he likes
    most = P.parameters(plant)["most.REFORMER"].value
    assert run(plant, Settings(overrides={"load.REFORMER": most})).outside == () and run(plant, Settings(overrides={"load.REFORMER": most + 1})).outside == ("load.REFORMER",)


def test_naphtha_that_meets_the_octane_limit_always_goes_into_gasoline():
    """A lower limit can only make more gasoline. The blend once took the wrong turn when the naphtha was better than the limit, and failed when both were equal."""
    plant = Plant.of_type("complex", 300.0)
    usual, naphtha = run(plant), P.parameters(plant)["octane.light_naphtha"].value
    assert usual.products["PETCHEM_NAPHTHA"] > 1
    for own in ({"octane_min": 0.0}, {"octane_min": naphtha}, {"octane.light_naphtha": 85.5, "octane.heavy_naphtha": 85.5}, {"octane.light_naphtha": 95.0, "octane.heavy_naphtha": 95.0}):
        r = run(plant, Settings(overrides=own))
        assert closes(r) and r.products["GASOLINE"] > usual.products["GASOLINE"] and r.products["PETCHEM_NAPHTHA"] < usual.products["PETCHEM_NAPHTHA"], own
    assert run(plant, Settings(overrides={"octane_min": 0.0})).products["PETCHEM_NAPHTHA"] == near(0.0)


def test_a_higher_vapor_pressure_limit_never_keeps_butane_out():
    plant = Plant.of_type("us_average", 300.0)
    made = [run(plant, Settings(overrides={"vapor_pressure_max": x})) for x in (0.0, 8.0, 10.1, 15.0, 51.0, 300.0)]
    gas = [r.products["LPG"] for r in made]
    assert all(closes(r) for r in made) and gas == sorted(gas, reverse=True) and gas[0] > gas[-1]
    assert closes(run(plant, Settings(overrides={"vapor_pressure.normal_butane": 10.1})))


def test_nobody_sells_more_butane_than_the_plant_makes():
    """A negative purchase is a net sale. The model once sold barrels that did not exist, and its balance did not close."""
    plant = Plant.of_type("us_average", 300.0)
    for own in ({"buy.normal_butane": -50.0}, {"buy.isobutane": -50.0}, {"buy.normal_butane": -50.0, "buy.isobutane": -50.0, "buy.heavy_gasoils": -100.0}):
        r = run(plant, Settings(overrides=own))
        assert closes(r) and sum(r.products.values()) + r.balance.losses <= 1.1 * r.balance.feed + sum(r.purchased.values()), own


@pytest.mark.parametrize("setting", ["alkylation.butylene.butylenes", "alkylation.propylene.propylene", "yield.HDT_GASOIL.treated_product"])
def test_a_setting_that_a_unit_cannot_do_without_must_be_above_zero(setting):
    with pytest.raises(ValueError, match="must be above zero"):
        run(Plant.of_type("complex"), Settings(overrides={setting: 0.0}))


def test_your_limit_on_a_unit_holds_and_is_named():
    plant = Plant.of_type("complex", 300.0)
    usual = run(plant)
    half = 50 * usual.unit("FCC").charge / plant.capacity["FCC"]
    r = run(plant, Settings(overrides={"most.FCC": half}))
    assert r.unit("FCC").charge <= half / 100 * plant.capacity["FCC"] + 1e-9 and r.unit("FCC").bottleneck and closes(r)
    named = {x.id: x for x in P.limits(r)}
    assert "your limit" in named["FCC"].text and named["FCC"].kbd == near(r.unit("FCC").waiting) and r.balance.feed == near(usual.balance.feed)


def test_the_naphtha_hydrotreater_holds_the_reformer_back_only_when_you_limit_it_or_it_is_out():
    """EIA lists less of this unit than some reformers need, because sites treat naphtha in other units too."""
    plant = Plant.of_type("complex", 300.0)
    usual = run(plant)
    small = replace(plant, capacity={**plant.capacity, "HDT_NAPHTHA": 10.0})
    r = run(small)
    assert r.products == near(usual.products) and "HDT_NAPHTHA" not in {x.id for x in P.limits(r)} and r.unit("HDT_NAPHTHA").load > 100
    for given in (Settings(availability={"HDT_NAPHTHA": 0.5}), Settings(overrides={"most.HDT_NAPHTHA": 20.0})):
        r = run(plant, given)
        named = {x.id: x for x in P.limits(r)}
        assert r.unit("REFORMER").charge < 0.6 * usual.unit("REFORMER").charge and named["HDT_NAPHTHA"].kbd == near(r.unit("HDT_NAPHTHA").waiting) and "REFORMER" not in named and closes(r)


def test_your_limit_on_the_crude_unit_holds_crude_back():
    plant = Plant.of_type("complex", 300.0)
    r = run(plant, Settings(0.95, overrides={"most.CDU": 60.0}))
    assert r.balance.feed == near(0.60 * plant.stream_kbd) and r.unit("CDU").waiting == near(0.95 * 300 - r.balance.feed) and closes(r)
    assert "of crude is not run" in {x.id: x.text for x in P.limits(r)}["CDU"]


def test_a_crude_unit_above_the_load_that_it_can_hold_still_runs_all_its_crude():
    plant = Plant.of_type("complex", 300.0)
    r = run(plant, Settings(1.05))
    assert r.balance.feed == near(315.0) and r.unit("CDU").overloaded
    assert "the most that it can hold over time" in {x.id: x.text for x in P.limits(r)}["CDU"]


@pytest.mark.parametrize("extra", [1.5, -1.5])
def test_a_plant_can_gain_or_lose_volume(extra):
    plant = Plant.of_type("complex")
    usual, r = run(plant), run(plant, Settings(overrides={"gain.extra": extra}))
    change = sum(r.products.values()) + r.balance.losses - sum(usual.products.values()) - usual.balance.losses
    assert closes(r) and r.balance.feed == near(usual.balance.feed) and change == pytest.approx(extra / 100 * usual.balance.feed, rel=0.15)
    assert (r.balance.gain - usual.balance.gain) * extra > 0


@pytest.mark.parametrize("type_id", ["conversion", "complex", "us_average"])
def test_the_shift_trades_gasoline_for_diesel(type_id):
    plant = Plant.of_type(type_id)
    steps = [run(plant, Settings(overrides=P.shifted(plant, x))) for x in (-1.0, -0.5, 0.0, 0.5, 1.0)]
    gasoline, diesel = ([r.products[p] for r in steps] for p in ("GASOLINE", "DISTILLATE"))
    assert gasoline == sorted(gasoline, reverse=True) and gasoline[0] > gasoline[-1] and diesel == sorted(diesel) and diesel[0] < diesel[-1]
    assert all(closes(r) and r.balance.feed == near(steps[2].balance.feed) and not r.outside for r in steps) and P.shifted(plant, 0.0) == {}
    with pytest.raises(ValueError, match="between -100% and 100%"):
        P.shifted(plant, 1.01)


@pytest.mark.parametrize("type_id", TYPES)
def test_a_type_has_the_size_that_you_asked_for(type_id):
    plant = Plant.of_type(type_id, 80.0)
    assert plant.calendar_kbd == 80.0 and 80.0 <= plant.stream_kbd <= 1.15 * 80.0              # a stream day has no stops, so its capacity is a little larger
    ratios = P.library().types[type_id]["unit_ratios"]
    assert {u: 100 * x / plant.stream_kbd for u, x in plant.capacity.items()} == near({u: ratios[u]["mid"] for u in plant.capacity})
    assert run(plant, Settings(0.9)).balance.feed == near(72.0)


# ---------------------------------------------------------------------------
# Outages
# ---------------------------------------------------------------------------
def test_half_an_outage_costs_less_than_a_whole_one():
    plant = Plant.of_type("complex")
    made = [run(plant, Settings(availability={"FCC": x})).products["GASOLINE"] for x in (1.0, 0.75, 0.5, 0.25, 0.0)]
    assert made == sorted(made, reverse=True) and made[0] > made[2] > made[4]


def test_three_causes_add_up_to_the_change():
    plant = Plant.of_type("complex")
    before, after = run(plant, Settings(0.95)), run(plant, Settings(0.85, "light_sweet", {"FCC": 0.0}))
    x = P.explain(before, after)
    for p in P.PRODUCTS:
        assert x.settings[p] + x.unit[p] + x.crude[p] == near(after.products[p] - before.products[p])
    assert x.unit["GASOLINE"] < 0 and sum(x.crude.values()) < 0 and x.crude["DISTILLATE"] < 0
    only = P.explain(before, run(plant, Settings(0.90)))
    assert not any(only.unit.values()) and not any(only.crude.values()) and only.settings["GASOLINE"] < 0


def test_gasoline_below_its_octane_limit_is_not_called_at_the_limit():
    """Without a reformer, the parts that are left can miss the octane. Then the plant cannot sell all of it as gasoline, and the reader must know."""
    r = run(Plant.of_type("complex", 300.0), Settings(availability={"REFORMER": 0.0}))
    least, said = P.setting(r, "outage_octane_min"), {x.id: x.text for x in P.limits(r)}["octane"]
    assert r.octane < least - 0.05 and f"{r.octane:.1f}, below the lowest allowed value of {least:.1f}" in said and "buy high-octane parts" in said


def test_a_unit_that_the_model_holds_back_in_an_outage_is_not_called_full():
    plant = Plant.of_type("complex", 300.0)
    r = run(plant, Settings(availability={"HCU": 0.0}))
    cracker, said = r.unit("FCC"), {x.id: x.text for x in P.limits(r)}["FCC"]
    assert cracker.bottleneck and cracker.charge < 0.9 * plant.capacity["FCC"] and "the most that the model gives it during an outage" in said and "full" not in said


def test_the_note_on_an_outage_gives_the_crude_cut_of_each_unit_and_what_the_plant_buys():
    """The cut is the weakest assumption of an outage. It differs by unit: a vacuum unit costs more crude than a cracker, not less."""
    plant, rules = Plant.of_type("complex", 300.0), {u["unit"]: u["crude_run_cut"] for u in OUTAGES["units"]}
    said = lambda out, **own: " ".join(P.outage_notes(run(plant, Settings(availability=out, overrides=own))))
    for u in ("VDU", "FCC", "COKER", "ALKY"):
        text, c = said({u: 0.0}), rules[u]
        assert f"{c['mid']:g} barrel{'' if c['mid'] == 1 else 's'} for each barrel of {'product' if u == 'ALKY' else 'feed'} that the {P.UNITS[u].lower()} loses (it could be {c['low']:g} to {c['high']:g})" in text and ("buys 50%" in text) == (u == "VDU"), u
    assert "0.7 barrels" in said({"FCC": 0.0}, **{"crude_cut.FCC": 0.7}) and "when the crude unit slows down or stops" in said({"CDU": 0.5}) and "when the crude unit and the vacuum unit slow down or stop" in said({"CDU": 0.5, "VDU": 0.0}) and "also cuts crude" not in said({"CDU": 0.5}) and said({}) == ""
    assert "buys" not in said({"CDU": 0.5}, outage_purchases=0.0)


def test_an_outage_says_how_far_its_weakest_assumption_reaches():
    """Nobody publishes how much crude a plant cuts. The least and the most that the file thinks possible give a wide range, and the reader must see it."""
    plant = Plant.of_type("complex", 300.0)
    usual, lost = run(plant).products, run(plant, Settings(availability={"FCC": 0.0}))
    least, most = P.cut_range(lost)
    middle = lambda x: x["DISTILLATE"] + x["JET"]
    central = {p: lost.products[p] - usual[p] for p in P.PRODUCTS}
    assert middle(most) < middle(central) < middle(least) < 0 and middle(most) < 3 * middle(least)
    direct = run(plant, Settings(availability={"FCC": 0.0}, overrides={"crude_cut.FCC": 2.5})).products
    assert most == near({p: direct[p] - usual[p] for p in P.PRODUCTS})
    said = " ".join(P.outage_notes(lost))
    assert f"With the lowest cut, the outage takes {-least['GASOLINE']:.1f} of gasoline and {-middle(least):.1f} of diesel and jet" in said and f"With the highest, it takes {-most['GASOLINE']:.1f} of gasoline and {-middle(most):.1f} of diesel and jet" in said
    for quiet in (Settings(), Settings(availability={"CDU": 0.5}), Settings(availability={"FCC": 0.0}, overrides={"crude_cut.FCC": 1.0})):
        assert P.cut_range(run(plant, quiet)) is None and "lowest cut" not in " ".join(P.outage_notes(run(plant, quiet)))


def test_random_runs_close_and_never_fail():
    """Any plant, crude, outage and setting inside its published range: the barrels add up, nothing is negative, and each text can be written."""
    chance = random.Random(3)
    for _ in range(300):
        plant = Plant.of_type(chance.choice(TYPES), chance.choice((40.0, 250.0)), chance.choice(tuple(P.library().regions)))
        crude, ranged = chance.choice(CRUDES), [p for p in P.parameters(plant).values() if p.low is not None and p.high is not None and p.group != "crude"]
        own = {p.id: chance.uniform(p.low, p.high) for p in chance.sample(ranged, chance.choice((0, 2, 6)))}
        given = Settings(chance.uniform(0.05, 1.2), crude, {u: chance.choice((0.0, chance.random())) for u in chance.sample(list(P.UNITS), chance.choice((0, 1, 3)))}, own)
        try:
            r = run(plant, given)
        except ValueError as refused:               # the ranges of two yields of one unit can exclude each other
            assert "add up" in str(refused) or "cannot be more" in str(refused), given
            continue
        assert closes(r) and min(r.products.values()) >= -1e-9, given
        assert all(x.text.endswith(".") for x in P.limits(r)) and all(isinstance(x, str) for x in (*P.outage_notes(r), *P.doubts(r))), given


def test_stopping_a_unit_that_is_not_there_changes_nothing():
    plant = Plant.of_type("simple")
    usual, r = run(plant), run(plant, Settings(availability={"COKER": 0.0, "FCC": 0.5}))
    assert plant.capacity["COKER"] == plant.capacity["FCC"] == 0 and r.products == usual.products and r.unit("COKER").load is None


def test_a_dead_crude_unit_stops_the_plant():
    r = run(Plant.of_type("complex"), Settings(availability={"CDU": 0.0}, overrides={"outage_purchases": 0.0}))
    assert r.balance.feed == 0 and max(r.products.values()) < 1e-6 and closes(r)
    fed = run(Plant.of_type("complex"), Settings(availability={"CDU": 0.0}))                    # with bought feed, the units behind it go on
    assert fed.balance.feed == 0 and 0 < fed.products["GASOLINE"] < run(Plant.of_type("complex")).products["GASOLINE"] and closes(fed) and P.limits(fed) and P.outage_notes(fed)


# ---------------------------------------------------------------------------
# Every number has a source or a reason
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("region", P.library().regions)
def test_every_setting_has_a_range_and_a_source_or_a_reason(region):
    """The model may not use a value outside its published range. Where no source exists, a note says why the value stands."""
    for plant in (Plant("x", "x", "region", region, dict.fromkeys(P.UNITS, 1.0), 1.0), Plant("x", "x", "refinery", region, dict.fromkeys(P.UNITS, 1.0), 1.0)):
        for p in P.parameters(plant).values():
            assert p.unit and p.name and p.basis in ("published", "assumption") and (p.source in P.library().sources if p.basis == "published" else p.note or p.source), p.id
            assert (p.low is None or p.low - 1e-9 <= p.value) and (p.high is None or p.value <= p.high + 1e-9), p.id


def test_a_changed_process_file_is_read_again(tmp_path):
    (tmp_path / "a").mkdir(), (tmp_path / "b").mkdir()
    for folder, day in (("a", "2026-01-01"), ("b", "2026-02-02")):
        (tmp_path / folder / "refining_process.json").write_text(json.dumps({**RAW, "as_of": day}), encoding="utf-8")
    assert [P.library(tmp_path / x).raw["as_of"] for x in ("a", "b")] == ["2026-01-01", "2026-02-02"]


# ---------------------------------------------------------------------------
# Plants from EIA's list
# ---------------------------------------------------------------------------
def test_a_site_has_the_capacities_of_its_own_rows(make_repo):
    plant = Plant.from_refinery(small_repo(make_repo), "coker-tx")
    has = SITES["coker-tx"][7]
    assert plant.capacity == near({u: has.get(P.EIA_UNIT[u], 0) / 1000 for u in P.UNITS})              # never the rows of the next year or of calendar days
    assert (plant.calendar_kbd, plant.region, plant.padd, plant.hydrocracker_distillate_pct) == (300.0, "RD_3B", "P3", 100.0)


def test_a_region_adds_up_its_sites(make_repo):
    repo = small_repo(make_repo)
    region, sites = Plant.from_region(repo, "P3"), P.sites(repo).values()
    assert region.sites == 4 and region.calendar_kbd == near(490.0) and all(region.capacity[u] == near(sum(s.capacity[u] for s in sites)) for u in P.UNITS)
    assert Plant.from_region(repo, "RD_3C").sites == 2


def test_missing_things_are_errors_and_never_zero(make_repo):
    repo = small_repo(make_repo)
    for call, message in ((lambda: Plant.from_refinery(repo, "parts-tx"), "no crude capacity for Delta Parts"), (lambda: Plant.from_refinery(repo, "atlantis"), "no refinery with this id"),
                          (lambda: Plant.from_region(repo, "P9"), "no averages for the region P9"), (lambda: Plant.from_region(repo, "P1"), "no refinery with crude capacity on the East Coast"),
                          (lambda: Plant.from_region(make_repo({("W", "utilization", "CRUDE", "P3"): pd.Series([90.0], index=pd.DatetimeIndex(["2026-12-18"], name="period"))}), "P3"), "no refinery list"),
                          (lambda: P.utilization(small_repo(make_repo, None), "P3"), "no weekly utilization")):
        with pytest.raises(LookupError, match=message):
            call()
    assert P.usual_utilization(small_repo(make_repo, None), Plant.from_region(repo, "P3")) is None              # the run then says that it uses the average of 2025


def test_a_site_with_a_coker_gets_heavier_crude_than_one_without(make_repo):
    """The crudes of all sites together hold as much residue as the average crude of their district."""
    repo = small_repo(make_repo)
    cut = lambda i: P.crude_record(Plant.from_refinery(repo, i))["yields"]["vacuum_residue"]["mid"]
    assert cut("coker-tx") > cut("skimmer-tx")
    sites = [Plant.from_refinery(repo, i) for i in ("coker-tx", "skimmer-tx")]
    average = P.crude_record(Plant.from_region(repo, "RD_3B"))["yields"]["vacuum_residue"]["mid"]
    assert sum(s.stream_kbd * cut(s.id) for s in sites) / sum(s.stream_kbd for s in sites) == pytest.approx(average, abs=0.01)


def test_alaska_and_hawaii_do_not_follow_the_rule_and_say_why(make_repo):
    """Alaska runs its own crude. The refinery in Hawaii sells fuel oil, so it cannot run the light crude that its units would fit."""
    at = lambda state: ("Far", "Far Inc", state, "P5", "P5", 60_000, 0, {"CDU": 63_000, "VDU": 20_000, "REFORMER": 9_000, "HDT_NAPHTHA": 10_000})
    big = ("Big", "Big Inc", "CA", "P5", "P5", 300_000, 0, {"CDU": 316_000, "VDU": 160_000, "COKER": 70_000, "FCC": 90_000, "REFORMER": 60_000, "HDT_NAPHTHA": 70_000})
    plants = P.sites(small_repo(make_repo, sites={"ak": at("AK"), "hi": at("HI"), "wa": at("WA"), "ca": big}))
    crude = {i: P.crude_record(p) for i, p in plants.items()}
    average = P.library().crudes[P.library().regions["P5"]["crude_id"]]
    assert crude["ak"]["id"] == "alaska_north_slope" and crude["hi"]["id"] == average["id"] and crude["wa"]["id"] == "fitted"
    assert all("BARREL's assumption" in crude[i]["note"] and crude[i]["basis"] == "assumption" for i in ("ak", "hi")) and "fuel oil" in crude["hi"]["note"]
    residue = {i: c["yields"]["vacuum_residue"]["mid"] for i, c in crude.items()}
    assert residue["wa"] < residue["hi"] < residue["ca"]
    assert sum(p.stream_kbd * residue[i] for i, p in plants.items()) / sum(p.stream_kbd for p in plants.values()) == pytest.approx(average["yields"]["vacuum_residue"]["mid"], abs=0.01)
    assert P.crude_record(plants["ak"], "light_sweet")["id"] == "light_sweet"            # your own choice comes first


def test_a_site_without_a_vacuum_unit_cracks_the_bottoms_of_its_crude_unit(make_repo):
    """Most of these bottoms is gasoil. The limit on residue in cracker feed counts only the vacuum residue in them."""
    units = {"CDU": 105_000, "FCC": 35_000, "REFORMER": 20_000, "HDT_NAPHTHA": 25_000, "ALKY": 8_000}
    odd = ("Odd", "Odd Inc", "TX", "P3", "RD_3B", 100_000, 0)
    plants = P.sites(small_repo(make_repo, sites={**SITES, "bare": (*odd, units), "split": (*odd, {**units, "VDU": 45_000})}))
    given = Settings(0.9, "light_sweet")
    bare, split = run(plants["bare"], given), run(plants["split"], given)
    per_100 = lambda r, x: 100 * x / r.balance.feed
    assert "needs a crude with little residue" in P.crude_record(plants["bare"])["note"] and "fits the coker" in P.crude_record(plants["coker-tx"])["note"]
    assert closes(bare) and per_100(bare, bare.products["RESID"]) < 6 and per_100(bare, bare.purchased["heavy_gasoils"]) < 8
    feed = {s.source: s.kbd for s in bare.streams if (s.target, s.material) == ("FCC", "residue")}["CDU"]
    cuts, limit = P.library().crudes["light_sweet"]["yields"], P.parameters(plants["bare"])["fcc_residue"]
    residue = cuts["vacuum_residue"]["mid"] / (cuts["vacuum_residue"]["mid"] + cuts["vacuum_gasoil"]["mid"])
    assert limit.value == limit.high and feed * residue <= limit.value / 100 * bare.unit("FCC").charge + 1e-6 and feed > limit.value / 100 * bare.unit("FCC").charge
    assert P.parameters(plants["split"])["fcc_residue"].value < limit.value and split.unit("VDU").charge > 0


def test_doubts_say_where_the_model_fits_a_site_badly(make_repo):
    odd = ("Odd", "Odd Inc", "TX", "P3", "RD_3B", 100_000, 0)
    repo = small_repo(make_repo, sites={**SITES, "no-treater": (*odd, {"CDU": 105_000, "REFORMER": 20_000}), "little-treater": (*odd, {"CDU": 105_000, "REFORMER": 20_000, "HDT_NAPHTHA": 5_000})})
    said = {i: " ".join(P.doubts(run(plant, Settings(0.9)))) for i, plant in P.sites(repo).items()}
    assert "EIA listed all crude capacity of this site as idle on 1 January 2026" in said["idle-la"] and "idle" not in said["cracker-la"]
    assert "lists a reformer here, but no naphtha hydrotreater" in said["no-treater"] and "EIA lists a capacity of 5 here" in said["little-treater"] and "naphtha hydrotreater" not in said["coker-tx"]


# ---------------------------------------------------------------------------
# The real list
# ---------------------------------------------------------------------------
@pytest.mark.data
def test_every_refinery_runs_and_closes(repo):
    plants = P.sites(repo)
    assert len(plants) > 100
    start = time.process_time()
    for plant in plants.values():
        r = run(plant, Settings(P.usual_utilization(repo, plant)))
        assert closes(r) and r.balance.feed > 0 and all(x >= -1e-9 for x in r.products.values()), plant.id
        assert all(u.charge <= u.limit + 1e-6 for u in r.units if u.id not in ("CDU", "HDT_NAPHTHA")), plant.id          # the crude unit runs what EIA's utilization asks for
        assert r.unit("HDT_NAPHTHA").charge <= 1.05 * r.unit("HDT_NAPHTHA").capacity or any("naphtha" in x for x in P.doubts(r)), plant.id
        assert min(r.products["RESID"], r.purchased["heavy_gasoils"]) < 0.1 * r.balance.feed, plant.id              # no site buys gasoil while it leaves its own as fuel oil
    assert (time.process_time() - start) / len(plants) < 0.03              # a screen waits for one or two runs


@pytest.mark.data
def test_the_crudes_of_all_sites_add_up_to_the_average_crude_of_their_district(repo):
    cut = lambda record: record["yields"]["vacuum_residue"]["mid"]
    plants = list(P.sites(repo).values())
    districts = {p.region for p in plants}
    assert len(districts) >= 10
    for district in districts:              # also PADD 5, where Alaska and Hawaii have a rule of their own
        own = [p for p in plants if p.region == district]
        together = sum(p.stream_kbd * cut(P.crude_record(p)) for p in own) / sum(p.stream_kbd for p in own)
        assert together == pytest.approx(P.library().crudes[P.library().regions[district]["crude_id"]]["yields"]["vacuum_residue"]["mid"], abs=0.01), district


@pytest.mark.data
@pytest.mark.parametrize("region", ["US", "P1", "P2", "P3", "P5"])
def test_in_a_real_region_a_lost_cracker_costs_gasoline_most(repo, region):
    plant = Plant.from_region(repo, region)
    base = run(plant, Settings(0.92))
    change = {u: {p: r.products[p] - base.products[p] for p in P.PRODUCTS} for u in ("FCC", "HCU") for r in (run(plant, Settings(0.92, availability={u: 0.0})),)}
    assert min(change["FCC"], key=change["FCC"].get) == "GASOLINE" and all(closes(r) for r in (base,))
    middle = {u: (x["DISTILLATE"] + x["JET"]) / base.unit(u).charge for u, x in change.items()}
    ratio = {u: middle[u] / (x["GASOLINE"] / base.unit(u).charge) for u, x in change.items()}
    assert ratio["HCU"] > ratio["FCC"]              # for each barrel of lost gasoline, a hydrocracker costs more diesel and jet


@pytest.mark.data
def test_a_site_that_closed_leaves_its_region_the_month_after(repo):
    """EIA's list describes 1 January, so a site that closed later stays in it."""
    changes = RAW["blending"]["capacity_changes_in_2026"]
    assert changes
    for change in changes:
        month = pd.Timestamp(change["date"]) + pd.offsets.MonthEnd(0)
        before, after = (Plant.from_region(repo.view(d), change["region"]) for d in (month.date(), (month + pd.Timedelta(days=5)).date()))
        assert before.closed == () and len(after.closed) == 1 and after.sites == before.sites - 1
        for u, x in change["capacity"]["values"].items():
            if u in P.UNITS:
                assert before.capacity[u] - after.capacity[u] == near(x / 1000, abs=1e-6), u
        assert Plant.from_region(repo.view((month + pd.Timedelta(days=5)).date()), change["region"], as_listed=True).capacity == near(dict(before.capacity))


@pytest.mark.data
@pytest.mark.parametrize("region", ["US", "P1", "P2", "P3", "P4", "P5"])
@pytest.mark.parametrize("as_of", [None, "2016-06-01", "2026-06-15"])
def test_the_usual_run_of_a_region_is_the_crude_run_of_the_weekly_report(repo, region, as_of):
    """EIA's yearly list misses what happens during the year. In August 2026 EIA stopped counting an idle unit on the East Coast."""
    then = repo.view(as_of) if as_of else repo
    plant = Plant.from_region(then, region)
    r = run(plant, Settings(P.usual_utilization(then, plant)))
    week, reported = then.latest(f"W.gross_inputs.CRUDE.{region}")
    assert week == P.utilization(then, region)[0] and r.balance.feed == pytest.approx(reported, rel=0.002)            # utilization has one decimal
    assert plant.calendar_from[1] == f"W.capacity_operable.CRUDE.{region}" and Plant.from_region(then, region, as_listed=True).calendar_from is None


@pytest.mark.data
def test_the_oil_that_is_not_crude_is_the_gap_between_two_series_of_eia(repo):
    """EIA's utilization counts gross inputs. On the West Coast they are several percent above the crude input that EIA reports in the same week."""
    for region in ("US", "P3", "P5"):
        gross, crude = (repo.get(f"W.{x}.CRUDE.{region}").tail(52) for x in ("gross_inputs", "refinery_inputs"))
        assert P.other_oil(repo, region) == near(100 * (1 - crude.sum() / gross.sum()), abs=1e-6)
    assert P.other_oil(repo, "P5") > 2 > P.other_oil(repo, "P3") > 0 and P.other_oil(repo, "RD_3B") is None


@pytest.mark.data
def test_a_past_view_uses_the_utilization_of_its_own_week(repo):
    for day in ("2020-05-10", "2024-02-15"):
        week, pct, key = P.utilization(repo.view(day), "P3")
        full = repo.get(key)
        assert week < pd.Timestamp(day) and pct == full[week] and pct != full.iloc[-1]
