"""The least-cost network. A small month that can be solved by hand, then the real dataset.

The hand-made month
-------------------
The East Coast needs 140 kb/d from outside, the Midwest 50. The Gulf Coast sends 150 net.

    flow                          cost   moved   limit
    Gulf to East, pipeline          3      60      90
    Gulf to East, ship              5      40      80
    Gulf to Midwest, pipeline       2      50      80
    Eastern Canada to East          2      20      30
    Northwest Europe to East        6      20      50

By hand: fill the pipeline (90) and Canada (30). Ships carry the other 10 that the Gulf must send, and
Europe the last 10. That costs 270 + 50 + 100 + 60 + 60 = 540 against 640 in the month.
One more barrel of demand in the East comes from Europe at $6. One more in the Gulf takes a barrel off a
ship (-$5) and Europe replaces it (+$6), so it costs $1. The Midwest is $2 more than the Gulf, so $3.
"""

import dataclasses
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from later_data import later_repo

from barrel.analytics import balances as B
from barrel.analytics import flow_data as D
from barrel.analytics import pricing as P
from barrel.core.taxonomy import PADDS, DataClass
from barrel.scenario import logistics as L
from barrel.scenario import network_data as N
from barrel.scenario import network_lp as M
from barrel.scenario import network_report as R

PIPE, SHIP, MIDWEST, CANADA, EUROPE = "P3>P1:pipeline", "P3>P1:marine", "P3>P2:pipeline", "TR:Eastern Canada>P1", "TR:Northwest Europe>P1"
BY_HAND = {PIPE: 90, SHIP: 10, MIDWEST: 50, CANADA: 30, EUROPE: 10}


# ---------------------------------------------------------------------------
# A month that can be solved on paper
# ---------------------------------------------------------------------------
def arc(id_: str, cost: float, moved: float | None, high: float, floor: float = 0.0) -> N.Arc:
    kind = "import" if id_.startswith("TR:") else "domestic"
    origin, rest = id_.split(">")
    destination, _, mode = rest.partition(":")
    mode = mode or "marine"
    route = L.Route(id_, mode, "houston", "linden", origin, destination, (), ("DISTILLATE",), L.Figure(L.Span.flat(cost), "source"), None, None, None)
    line = L.CostLine("transport", "transport", "Freight", "source", L.Span(cost * 0.8, cost, cost * 1.5))
    return N.Arc(id_, kind, origin, destination, mode, route, (line,), moved, DataClass.UNAVAILABLE if moved is None else DataClass.REPORTED, None, moved, high, high, "2025-01-31", None,
                 floor=floor, floor_note="Only ships reach Florida." if floor else "")


def paper(*arcs: N.Arc, flex: tuple[N.Flex, ...] = (), imports_high: float = 100.0, demand: float = 200.0, days: int = 30) -> N.Month:
    """A month from its flows alone, with a last resort in every region."""
    regions = {r: N.RegionMonth(r, {"demand": {"value": demand}}, 0.0, imports_high, None, None, None, None) for r in PADDS}
    last = tuple(N.Flex(kind, r, limit, "") for r in PADDS for kind, limit in (("unmet", demand), ("surplus", 1e6)))
    return N.Month("DISTILLATE", pd.Timestamp(2025, 6, days) if days == 30 else pd.Timestamp(2025, 2, days), days, 100.0, "", regions, arcs, (), flex + last, (), ())


@pytest.fixture
def m() -> N.Month:
    return paper(arc(PIPE, 3, 60, 90), arc(SHIP, 5, 40, 80), arc(MIDWEST, 2, 50, 80), arc(CANADA, 2, 20, 30), arc(EUROPE, 6, 20, 50))


def flows(p: M.Problem, s: M.Solution) -> dict[str, float]:
    return {c.id: float(x) for c, x in zip(p.columns, s.x) if c.arc}


def used(p: M.Problem, s: M.Solution) -> dict[str, float]:
    """Changes in stocks, exports, output and unmet demand that the answer needed."""
    return {c.id: float(x) for c, x in zip(p.columns, s.x) if c.flex and x > 1e-6}


def test_the_cheapest_pattern_matches_the_answer_by_hand(m):
    p = M.build(m)
    s = M.solve(p)
    assert flows(p, s) == pytest.approx(BY_HAND)
    assert s.cost == pytest.approx(540) and sum(M.cost_parts(p, M.actual_flows(p)).values()) == pytest.approx(640)
    assert not used(p, s)


def test_the_saving_splits_into_routes_and_imports(m):
    p = M.build(m)
    gap = M.explain_gap(p, M.solve(p))
    assert gap["total"] == pytest.approx(100)
    assert gap["routes"] == pytest.approx(30 * (5 - 3)) and gap["imports"] == pytest.approx(10 * (6 - 2))


def test_shadow_prices_match_the_answer_by_hand(m):
    p = M.build(m)
    by_region = {q.region: q for q in M.shadows(p, M.solve(p))}
    for region, worth in {"P1": 6, "P2": 3, "P3": 1}.items():
        q = by_region[region]
        assert (q.dual, q.more, q.less) == pytest.approx((worth, worth, worth)) and q.confirmed
    changes = {p.columns[j].id: d for j, d in by_region["P3"].moves}
    assert changes == pytest.approx({SHIP: 1, EUROPE: -1})


def test_every_solve_runs_on_one_thread(m, monkeypatch):
    """HiGHS ended the whole server when several web requests called it at once. A test of the crash itself would end the tests too."""
    import scipy.optimize
    real, seen = scipy.optimize.linprog, []

    def watched(*args, **rules):
        seen.append(threading.get_ident())
        return real(*args, **rules)

    monkeypatch.setattr(scipy.optimize, "linprog", watched)
    p = M.build(m)
    with ThreadPoolExecutor(4) as callers:
        assert list(callers.map(lambda _: M.solve(p).cost, range(12))) == pytest.approx([540] * 12)
    M._load_solver.cache_clear()
    M.prepare_solver()                                   # loading in the background uses the same thread
    assert M.solve(p).cost == pytest.approx(540)
    assert len(seen) == 15 and len(set(seen)) == 1 and seen[0] != threading.get_ident()


@pytest.mark.parametrize("region, worth", [("P1", 6.0), ("P2", 3.0), ("P3", 1.0)])
def test_a_new_problem_with_one_more_barrel_of_demand_costs_the_shadow_price(m, region, worth):
    before, after = M.solve(M.build(m)), M.solve(M.build(m, M.Settings(demand=((region, 1.0),))))
    assert after.cost - before.cost == pytest.approx(worth)


def test_the_worth_of_a_limit_is_what_one_more_barrel_of_room_saves(m):
    p = M.build(m)
    s = M.solve(p)
    room = float(s.at_limit[p.position[PIPE]])
    wider = M.solve(M.build(m, M.Settings(edits=(M.Edit(PIPE, limit=91.0),))))
    assert room == pytest.approx(2) and s.cost - wider.cost == pytest.approx(room)


def test_an_unused_trip_says_how_much_too_dear_it_is(m):
    p = M.build(dataclasses.replace(m, arcs=(*m.arcs, arc("TR:India>P1", 12, 0, 40))))
    s = M.solve(p)
    assert flows(p, s)["TR:India>P1"] == 0 and s.at_floor[p.position["TR:India>P1"]] == pytest.approx(6)
    at_the_margin = M.build(p.month, M.Settings(edits=(M.Edit("TR:India>P1", cost=5.99),)))
    assert flows(at_the_margin, M.solve(at_the_margin))["TR:India>P1"] == pytest.approx(10)


def test_the_cost_from_shadow_prices_equals_the_cost_from_flows(m):
    for settings in (M.Settings(), M.Settings(committed_pct=50), M.Settings(demand=(("P1", 90.0),)), M.Settings(edits=(M.Edit("imports>P1", limit=20.0),))):
        p = M.build(m, settings)
        s = M.solve(p)
        assert M.dual_value(p, s) == pytest.approx(s.cost) and sum(M.cost_parts(p, s.x).values()) == pytest.approx(s.cost)
        assert max(M.breaches(p, s.x).values()) < 1e-6


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------
def test_a_cut_corridor_is_felt_at_both_ends(m):
    """Barrels that cannot leave the Gulf Coast stay there, and the East Coast has to find the same number elsewhere."""
    p = M.build(m, M.Settings(edits=(M.Edit(PIPE, limit=30.0), M.Edit(SHIP, limit=10.0))))
    s = M.solve(p)
    x = flows(p, s)
    lost = 60 + 40 - (x[PIPE] + x[SHIP])
    stuck, gained = used(p, s).get("surplus:P3", 0.0), x[CANADA] + x[EUROPE] - 40
    assert lost == pytest.approx(60) and stuck == pytest.approx(60)
    assert gained + used(p, s).get("unmet:P1", 0.0) == pytest.approx(60)
    for r in PADDS:                                      # every barrel that leaves one region arrives in another
        net = sum(v * sign for c, v in zip(p.columns, s.x) for place, sign in c.ends if place == r)
        assert net == pytest.approx(p.need[r])


def test_the_last_resorts_are_used_in_order_of_cost(m):
    ways = (N.Flex("draw", "P1", 15.0, ""), N.Flex("fewer_exports", "P1", 15.0, ""), N.Flex("more_output", "P1", 15.0, ""))
    p = M.build(dataclasses.replace(m, flex=ways + m.flex), M.Settings(demand=(("P1", 80.0),)))     # imports can add 40 of these
    s = M.solve(p)
    assert used(p, s) == pytest.approx({"draw:P1": 15, "fewer_exports:P1": 15, "more_output:P1": 10})
    assert p.lever_costs == {"stocks": 15, "exports": 20, "output": 25, "unmet": 100}
    dearest = max(c.cost for c in p.columns if c.arc)
    assert dearest < p.lever_costs["stocks"] < p.lever_costs["exports"] < p.lever_costs["output"] < p.lever_costs["unmet"]


def test_demand_that_nothing_can_supply_is_reported_as_unmet(m):
    p = M.build(m, M.Settings(demand=(("P1", 150.0),)))
    s = M.solve(p)
    # Canada and Europe can add 40 to what they brought. The Gulf Coast has no spare barrels: each one it sends must be replaced there.
    assert used(p, s)["unmet:P1"] == pytest.approx(150 - 40) and M.cost_parts(p, s.x)["unmet"] == pytest.approx(110 * 100)


def test_a_minimum_and_a_committed_share_are_kept(m):
    held = M.build(dataclasses.replace(m, arcs=tuple(arc(SHIP, 5, 40, 80, floor=35.0) if a.id == SHIP else a for a in m.arcs)))
    assert flows(held, M.solve(held))[SHIP] == pytest.approx(35)
    p = M.build(m, M.Settings(committed_pct=50))
    x = flows(p, M.solve(p))
    assert x[SHIP] == pytest.approx(20) and x[EUROPE] == pytest.approx(10) and all(x[a.id] >= a.moved / 2 - 1e-6 for a in m.arcs)
    everything = M.build(m, M.Settings(committed_pct=100))
    assert flows(everything, M.solve(everything)) == pytest.approx({a.id: a.moved for a in m.arcs})


def test_barrels_that_cross_a_border_both_ways_are_kept_unless_the_user_says_otherwise():
    there, back = "P1>P2:pipeline", "P2>P1:pipeline"
    m = paper(arc(there, 1, 30, 60), arc(back, 1, 20, 60))
    kept, free = M.build(m), M.build(m, M.Settings(keep_two_way=False))
    assert flows(kept, M.solve(kept)) == pytest.approx({there: 30, back: 20})
    assert flows(free, M.solve(free)) == pytest.approx({there: 10, back: 0})
    assert M.explain_gap(kept, M.solve(kept)) == pytest.approx({"total": 0, "routes": 0, "imports": 0, "both_ways": 40})


def test_imports_together_stay_within_their_highest_month(m):
    p = M.build(dataclasses.replace(m, regions={r: dataclasses.replace(x, imports_high=40.0) for r, x in m.regions.items()}), M.Settings(demand=(("P1", 25.0),)))
    s = M.solve(p)
    x = flows(p, s)
    assert x[CANADA] + x[EUROPE] == pytest.approx(40) and used(p, s)["unmet:P1"] == pytest.approx(25)
    assert float(s.group[[g.id for g in p.groups].index("imports>P1")]) == pytest.approx(100 - 6)


def with_held(m: N.Month, volume: float, high: float) -> N.Month:
    """The month with imports from Mexico that have no public cost, and with a highest month for all imports together."""
    return dataclasses.replace(m, held=(N.Held("TR:Mexico>P1", "Mexico to the East Coast", volume, "No cost."),), regions={r: dataclasses.replace(x, imports_high=high) for r, x in m.regions.items()})


def test_imports_without_a_public_cost_count_under_the_cap(m):
    """The highest month is a figure for all imports. 15 of the 60 kb/d have no cost, so the others may bring 45."""
    p = M.build(with_held(m, 15.0, 60.0), M.Settings(demand=(("P1", 25.0),)))
    s = M.solve(p)
    x = flows(p, s)
    assert x[CANADA] + x[EUROPE] == pytest.approx(45) and used(p, s)["unmet:P1"] == pytest.approx(20)
    rule = next(g for g in R._groups(p) if g["id"] == "imports>P1")
    assert rule["limit"]["value"] == pytest.approx(60) and "15.0 kb/d under this limit has no public cost" in rule["text"]
    full = next(b for b in R._binding(p, s) if b["kind"] == "together")                  # one barrel more of room brings a barrel from Europe instead of unmet demand
    assert full["volume"]["value"] == pytest.approx(60) and full["text"].endswith("One more barrel of room would save $94.00.")
    as_it_was = M.build(with_held(m, 15.0, 55.0))
    assert max(M.breaches(as_it_was, M.actual_flows(as_it_was)).values()) < 1e-9


def test_a_cap_below_the_imports_without_a_cost_replaces_them_too(m):
    """The user allows 10 kb/d. The 15 from Mexico alone are more than that, so 5 of them need a substitute."""
    month = with_held(m, 15.0, 60.0)
    p = M.build(month, M.Settings(edits=(M.Edit("imports>P1", limit=10.0),)))
    s = M.solve(p)
    x = flows(p, s)
    assert x[CANADA] + x[EUROPE] == pytest.approx(0) and p.need["P1"] == pytest.approx(M.build(month).need["P1"] + 5)
    assert next(g for g in R._groups(p) if g["id"] == "imports>P1")["limit"] == {"value": 10.0, "unit": "kb/d", "data_class": DataClass.SCENARIO, "ref": None, "period": "2025-06-30", "note": None}
    assert any("below the 15.0 kb/d that have no public cost" in w for w in R._warnings(p, s))
    gap = M.explain_gap(p, s)
    assert gap["total"] == pytest.approx(gap["routes"] + gap["imports"])


def test_the_next_barrel_cannot_come_from_an_origin_whose_region_is_full(m):
    """Europe has room of its own, but the cap on all imports to the East Coast leaves none."""
    p = M.build(with_held(m, 0.0, 40.0))
    s = M.solve(p)
    assert flows(p, s)[EUROPE] == pytest.approx(10) and EUROPE not in {o["id"] for o in R._options(p, s, "P1")}
    free = M.build(with_held(m, 0.0, 60.0))
    assert next(o for o in R._options(free, M.solve(free), "P1") if o["id"] == EUROPE)["room"] == pytest.approx(20)


def test_a_change_in_stocks_is_called_a_need_only_when_trips_cannot_do_it():
    """India to the West Coast, on to the Gulf and up to the East costs 10 + 14 + 3 = $27 a barrel. A barrel from stocks costs $20."""
    def said(room: float) -> str:
        month = paper(arc("TR:India>P5", 10, 0, 50), arc("P5>P3:marine", 14, 0, room), arc(PIPE, 3, 60, 90), flex=(N.Flex("draw", "P1", 30.0, ""),))
        p = M.build(month, M.Settings(demand=(("P1", 10.0),)))
        s = M.solve(p)
        assert used(p, s) == pytest.approx({"draw:P1": 10}) and M.trips_are_enough(p) == (room >= 10)
        return R._beyond_trips(p, s.x)

    assert "Trips alone could do it, but for more money, so the model chooses to draw more from stocks on the East Coast (10 kb/d)" in said(50.0)
    assert "Trips alone cannot do it, so the model has to draw more from stocks on the East Coast (10 kb/d)" in said(5.0)


def test_the_check_sees_every_kind_of_broken_rule(m):
    """The proof is worth nothing if it cannot fail."""
    p = M.build(m, M.Settings(edits=(M.Edit("imports>P1", limit=60.0), M.Edit(SHIP, minimum=5.0))))
    good = M.solve(p).x
    assert max(M.breaches(p, good).values()) < 1e-6

    def bent(changes: dict[str, float]) -> dict[str, float]:
        x = good.copy()
        for id_, v in changes.items():
            x[p.position[id_]] = v
        return M.breaches(p, x)

    assert bent({PIPE: good[p.position[PIPE]] - 7})["balance"] == pytest.approx(7)
    assert bent({PIPE: 95})["limit"] == pytest.approx(5)
    assert bent({SHIP: 1})["minimum"] == pytest.approx(4)
    assert bent({CANADA: 30, EUROPE: 42})["rules"] == pytest.approx(12)


def _with(p: M.Problem, s: M.Solution, id_: str, change: float) -> M.Solution:
    """The same answer with one flow altered, as if the solver had made a mistake."""
    x = s.x.copy()
    x[p.position[id_]] += change
    return dataclasses.replace(s, x=x)


@pytest.mark.parametrize("check, spoil", [
    ("cost", lambda p, s, q: (dataclasses.replace(s, cost=s.cost - 0.01), q)),
    ("balance", lambda p, s, q: (_with(p, s, EUROPE, 0.01), q)),
    ("limits", lambda p, s, q: (_with(p, s, PIPE, 0.01), q)),
    ("dual", lambda p, s, q: (dataclasses.replace(s, shadow=s.shadow + np.array([0.01, 0, 0, 0, 0])), q)),
    ("shadow", lambda p, s, q: (s, [dataclasses.replace(q[0], dual=q[0].dual + 0.01), *q[1:]])),
    ("actual", lambda p, s, q: (dataclasses.replace(s, cost=640.01), q)),
])
def test_a_wrong_answer_fails_its_check(m, check, spoil):
    """Each check must be able to fail, or it proves nothing."""
    p = M.build(m)
    s = M.solve(p)
    shadow = M.shadows(p, s)
    assert all(c["passed"] is True for c in R.checks(p, s, shadow)) and R.verified(R.checks(p, s, shadow))
    proof = R.checks(p, *spoil(p, s, shadow))
    assert next(c for c in proof if c["id"] == check)["passed"] is False and not R.verified(proof)


def test_prices_that_only_give_the_right_total_do_not_prove_the_minimum(m):
    """Raise the East's price by $1 and cut the Midwest's by 140/50. The total stays at 540, but the prices no longer explain what a trip costs."""
    p = M.build(m)
    s = M.solve(p)
    assert M.dual_breach(p, s) < 1e-9
    other = s.shadow.copy()
    other[0], other[1] = other[0] + 1, other[1] - p.need["P1"] / p.need["P2"]
    wrong = dataclasses.replace(s, shadow=other)
    assert M.dual_value(p, wrong) == pytest.approx(s.cost) and M.dual_breach(p, wrong) >= 1
    assert next(c for c in R.checks(p, wrong, M.shadows(p, s)) if c["id"] == "dual")["passed"] is False
    assert M.dual_breach(p, dataclasses.replace(s, at_limit=-s.at_limit)) >= 2                  # a limit cannot be worth less than nothing


def test_a_flow_through_another_region_is_called_one():
    """Two barrels more go from the Gulf to the East Coast by pipeline and on to the West Coast by ship. Those two trips may not meet."""
    m = paper(arc(PIPE, 3, 60, 90), arc("P1>P5:marine", 9, 0, 10), arc("P3>P5:marine", 13, 2, 10), arc(EUROPE, 6, 20, 50))
    p = M.build(m)
    s = M.solve(p)
    why = lambda id_: R._why(L.book(), p.columns[p.position[id_]], p.position[id_], float(s.x[p.position[id_]]) - p.columns[p.position[id_]].arc.moved, p, s)
    assert flows(p, s)["P1>P5:marine"] == pytest.approx(2)
    assert "only pass through the East Coast" in why("P1>P5:marine") and "pass through" not in why(PIPE)


def test_a_month_that_ends_below_every_weekly_level_allows_no_draw():
    """EIA's monthly count can end lower than any week did. The lowest level shown must not stand above the level that the month had."""
    now = pd.Series({"exports": 5.0, "refinery_production": 50.0, "product_supplied": 100.0})
    draw = lambda end: next(f for f in N._flex("P2", pd.Timestamp("2026-09-30"), now, pd.DataFrame([now]), end, 41.8, pd.Timestamp("2026-09-25"), 62.0) if f.kind == "draw")
    assert draw(40.8).limit == 0 and draw(40.8).note.startswith("The month ended at 40.8 MMbbl, below every weekly level since 2010.")
    assert draw(44.8).limit == pytest.approx(3000 / 30) and draw(44.8).note.startswith("The lowest weekly level since 2010 was 41.8 MMbbl on 25 September 2026.")


def test_a_movement_that_eia_did_not_report_is_not_shown_as_zero():
    m = paper(arc(PIPE, 3, 60, 90), arc(SHIP, 5, None, 80))
    p = M.build(m)
    row = R.flow_row(L.book(), p.columns[p.position[SHIP]], p)
    assert row["actual"]["value"] is None and row["actual"]["data_class"] is DataClass.UNAVAILABLE and "did not report" in row["actual"]["note"]


# ---------------------------------------------------------------------------
# The price of the barrel, before its trip
# ---------------------------------------------------------------------------
def test_fuel_credits_and_the_example_price_cancel_until_the_user_types_one():
    """The Gulf Coast price holds the credits and a foreign price does not, so an importer ends up level."""
    credits, origin = N.entry_lines("GASOLINE", 100.0)
    for case in L.CASES:
        assert credits.value(100, case) == pytest.approx(L.fuel_credits().at(case)) and credits.value(100, case) + origin.value(100, case) == pytest.approx(0)
    assert credits.data_class is origin.data_class is DataClass.SCENARIO and L.BASIS[origin.basis] == "Hypothetical example" and origin.how.startswith("Hypothetical")
    credits, origin = N.entry_lines("GASOLINE", 100.0, price=97.0)
    assert origin.value(100) == pytest.approx(-3) and origin.basis == "yours" and credits.value(100) == pytest.approx(5.88)
    credits, origin = N.entry_lines("GASOLINE", 100.0, credits=8.0)
    assert credits.value(100) == 8 and credits.basis == "yours" and origin.value(100) == pytest.approx(-5.88)              # the price stays, so the change in credits shows
    (only,) = N.entry_lines("JET", 100.0)
    assert only.id == "origin" and only.value(100) == 0                                                                   # nobody owes credits on jet fuel


def test_a_cheaper_origin_wins_barrels_and_dearer_credits_do_not(m):
    """Europe costs $4 more to reach than Canada. At a price $5 below Canada's it brings all 40 kb/d of the imports."""
    m = dataclasses.replace(m, prices={"TR:Eastern Canada": N.StartPrice("TR:Eastern Canada", 94.12, "example", ""), "TR:Northwest Europe": N.StartPrice("TR:Northwest Europe", 94.12, "example", "")})
    base = M.build(m)
    cheap = M.build(m, M.Settings(prices=(("TR:Northwest Europe", 94.12 - 5),)))
    s = M.solve(cheap)
    x = flows(cheap, s)
    assert x[EUROPE] == pytest.approx(40) and x[CANADA] == 0 and x[PIPE] == pytest.approx(90)
    assert cheap.columns[cheap.position[EUROPE]].cost == pytest.approx(6 - 5) and cheap.month.prices["TR:Northwest Europe"].basis == "yours"
    dear = M.build(m, M.Settings(credits=5.88 + 2))
    t = M.solve(dear)
    assert flows(dear, t) == pytest.approx(BY_HAND) and t.cost - M.solve(base).cost == pytest.approx(2 * 40)             # both origins pay it, and the total they bring is fixed


def test_price_gaps_between_regions_do_not_change_the_cheapest_routes(m):
    """Buy each barrel at its region's price and sell it at the next one's: the bill moves by the same amount for every pattern."""
    worth = {"P1": 107.0, "P2": 104.0, "P3": 100.0, "P4": 101.0, "P5": 115.0}
    traded = dataclasses.replace(m, arcs=tuple(a if a.kind == "import" else dataclasses.replace(a, lines=(*a.lines, L.CostLine("gap", "origin", "gap", "source", L.Span.flat(worth[a.origin] - worth[a.destination])))) for a in m.arcs))
    traded = dataclasses.replace(traded, arcs=tuple(dataclasses.replace(a, lines=(*a.lines, L.CostLine("gap", "origin", "gap", "source", L.Span.flat(100 - worth[a.destination])))) if a.kind == "import" else a for a in traded.arcs))
    p, q = M.build(m), M.build(traded)
    assert flows(q, M.solve(q)) == pytest.approx(flows(p, M.solve(p)))
    moved = sum(worth[r] * v for r, v in p.need.items())                                                                  # what the regions receive, at their own price
    assert M.solve(p).cost - M.solve(q).cost == pytest.approx(moved - 100 * 40)


def test_a_typed_trip_cost_leaves_the_credits_and_the_price_in_place(m):
    p = M.build(m, M.Settings(credits=8.0, edits=(M.Edit(EUROPE, cost=1.0),)))
    assert p.columns[p.position[EUROPE]].cost == pytest.approx(1.0 + 8.0 - 5.88)
    row = R.flow_row(L.book(), p.columns[p.position[EUROPE]], p)
    assert row["trip_cost"] == pytest.approx(1.0) and row["cost"]["value"] == pytest.approx(3.12)


# ---------------------------------------------------------------------------
# What the user can change
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("settings, error, words", [
    (M.Settings(case="middle"), ValueError, "low, mid or high"),
    (M.Settings(committed_pct=120), ValueError, "between 0% and 100%"),
    (M.Settings(edits=(M.Edit("P9>P1:pipeline", cost=1.0),)), LookupError, "no movement called"),
    (M.Settings(edits=(M.Edit(PIPE, cost=-1.0),)), ValueError, "The cost for Gulf Coast to the East Coast by pipeline must be between 0 and 100,000"),
    (M.Settings(edits=(M.Edit(PIPE, limit=float("nan")),)), ValueError, "must be between 0 and 100,000"),
    (M.Settings(edits=(M.Edit(PIPE, limit=5.0, minimum=6.0),)), ValueError, "above its limit"),
    (M.Settings(demand=(("P7", 1.0),)), LookupError, "Unknown region"),
    (M.Settings(demand=(("P1", 201.0),)), ValueError, "larger than all the demand"),
    (M.Settings(demand=(("P1", float("nan")),)), ValueError, "larger than all the demand"),
    (M.Settings(unmet=-1.0), ValueError, "between \\$0 and \\$10,000"),
    (M.Settings(prices=(("TR:Atlantis", 90.0),)), LookupError, "Unknown place"),
    (M.Settings(edits=(M.Edit("imports>P1", cost=3.0),)), ValueError, "only a limit for all imports to the East Coast"),
    (M.Settings(edits=(M.Edit("imports>P1", minimum=3.0),)), ValueError, "only a limit"),
    (M.Settings(prices=(("P1", 3000.0),)), ValueError, "wrong unit"),
    (M.Settings(prices=(("P1", 3.10),)), ValueError, "wrong unit"),
    (M.Settings(prices=(("P1", 90.0), ("P1", 91.0))), ValueError, "one price for each place"),
    (M.Settings(credits=-1.0), ValueError, "between \\$0 and \\$100"),
])
def test_impossible_settings_are_refused_in_plain_words(m, settings, error, words):
    with pytest.raises(error, match=words):
        M.build(m, settings)


def test_the_users_own_cost_and_limit_replace_ours(m):
    p = M.build(m, M.Settings(edits=(M.Edit(EUROPE, cost=1.0), M.Edit(CANADA, limit=0.0))))
    x = flows(p, M.solve(p))
    assert x[EUROPE] == pytest.approx(40) and x[CANADA] == 0
    assert p.columns[p.position[CANADA]].limit_basis == "yours"


def test_limits_with_no_answer_say_what_to_do(m):
    settings = M.Settings(edits=(M.Edit(CANADA, minimum=20.0), M.Edit(EUROPE, minimum=20.0), M.Edit("imports>P1", limit=30.0)))
    with pytest.raises(ValueError, match="Raise a limit or lower a minimum"):
        M.solve(M.build(m, settings))


def test_one_impossible_case_does_not_hide_the_others(m):
    p = M.build(m, M.Settings(edits=(M.Edit(CANADA, minimum=20.0), M.Edit(EUROPE, minimum=20.0))))
    tight = dataclasses.replace(m, regions={r: dataclasses.replace(x, imports_high=40.0) for r, x in m.regions.items()})
    p = M.build(tight, p.settings)
    cases = {c.id: c for c in M.what_if(p)}
    assert cases["limits_down"].solution is None and cases["demand_up"].solution is not None
    row = R._case_row(cases["limits_down"], M.solve(p), p)
    assert row["cost"]["value"] is None and row["cost"]["data_class"] is DataClass.UNAVAILABLE and "No pattern" in row["text"]


def test_a_cap_on_all_imports_does_not_stop_the_explanation(m):
    """The split of the saving holds imports at what arrived, which can be above the user's own cap."""
    p = M.build(m, M.Settings(edits=(M.Edit("imports>P1", limit=20.0),)))
    gap = M.explain_gap(p, M.solve(p))
    assert gap["total"] == pytest.approx(gap["routes"] + gap["imports"])


def test_a_total_uses_the_days_of_its_month():
    june, february = paper(arc(PIPE, 3, 100, 100)), paper(arc(PIPE, 3, 100, 100), days=28)
    # 100 kb/d x $3 x 30 days = $9 million; 28 days = $8.4 million
    assert R.million(M.solve(M.build(june)).cost, june) == pytest.approx(9.0) and R.million(M.solve(M.build(february)).cost, february) == pytest.approx(8.4)


# ---------------------------------------------------------------------------
# The real dataset
# ---------------------------------------------------------------------------
PRODUCTS = ("DISTILLATE", "ULSD", "GASOLINE", "JET")


@pytest.fixture(scope="module")
def answers(repo) -> dict[str, dict]:
    return {p: json.loads(json.dumps(R.optimise(repo, p), default=str, allow_nan=False)) for p in PRODUCTS}


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_the_real_answer_holds_when_it_is_worked_out_again_from_the_returned_flows(answers, repo, product):
    """Nothing here uses the solver: only the flows, costs, limits and regions that the screen receives."""
    a = answers[product]
    rows, days = a["flows"], a["days"]
    assert days == N.month(repo, product).period.days_in_month

    for f in rows:
        assert f["minimum"]["value"] - 1e-6 <= f["optimised"]["value"] <= f["limit"]["value"] + 1e-6, f["id"]
    cost = sum(f["optimised"]["value"] * f["cost"]["value"] for f in rows) * days / 1000
    assert cost + a["totals"]["last_resort"]["value"] == pytest.approx(a["totals"]["optimised"]["value"], abs=1e-6)
    was = sum((f["actual"]["value"] or 0.0) * f["cost"]["value"] for f in rows) * days / 1000
    assert was == pytest.approx(a["totals"]["actual"]["value"], abs=1e-6)

    for r in PADDS:
        net = {k: sum((f[k]["value"] or 0.0) * ((f["destination"]["id"] == r) - (f["origin"]["id"] == r)) for f in rows) for k in ("actual", "optimised")}
        row = next(x for x in a["regions"] if x["id"] == r)
        sign = {"Draw more from stocks": 1, "Export less": 1, "Refine more": 1, "Put more into stocks": -1, "Export more": -1, "Refine less": -1}
        extra = sum(sign[c["label"]] * c["volume"]["value"] for c in row["changes"]) + row["unmet"]["value"]
        assert net["optimised"] + extra == pytest.approx(net["actual"], abs=1e-6), r

    together = {x["id"].split(">")[1]: x["limit"]["value"] for x in a["rules"] if x["kind"] == "imports"}
    for r, limit in together.items():
        held = sum(h["volume"]["value"] for h in a["held"] if h["id"].startswith("TR:") and h["id"].endswith(f">{r}"))
        assert held + sum(f["optimised"]["value"] for f in rows if f["kind"] == "import" and f["destination"]["id"] == r) <= limit + 0.05
    assert all(r["stocks_minimum"]["value"] <= r["stocks_end"]["value"] for r in a["regions"] if r["stocks_end"]["value"] is not None)
    for x in (x for x in a["rules"] if x["kind"] == "two_way"):
        start, end = x["id"].split(">")[1:]
        assert sum(f["optimised"]["value"] for f in rows if f["origin"]["id"] == start and f["destination"]["id"] == end) >= x["limit"]["value"] - 1e-6
    assert a["verified"] and all(c["passed"] for c in a["checks"])


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_the_real_shadow_prices_survive_a_second_solve(repo, answers, product):
    """Build the whole problem again with 1 kb/d more demand, one region at a time."""
    m = N.month(repo, product)
    base = M.solve(M.build(m)).cost
    for row in answers[product]["regions"]:
        again = M.solve(M.build(m, M.Settings(demand=((row["id"], 1.0),)))).cost - base
        assert again == pytest.approx(row["one_more"]["one_less"]["value"], abs=1e-6)
        assert row["one_more"]["confirmed"]


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_the_real_month_passes_every_rule_and_is_never_cheaper_than_the_answer(repo, product):
    for at in (None, "2024-01", "2022-10"):
        p = M.build(N.month(repo, product, at))
        x = M.actual_flows(p)
        assert max(M.breaches(p, x).values()) < 1e-9
        assert M.solve(p).cost <= sum(M.cost_parts(p, x).values()) + 1e-6


@pytest.mark.data
@pytest.mark.parametrize("product", PRODUCTS)
def test_the_solver_answers_in_under_300_ms(repo, product):
    """The best of five, because a single one can wait for other programs on a busy computer."""
    p = M.build(N.month(repo, product))
    assert min(M.solve(p).ms for _ in range(5)) < 300


@pytest.mark.data
@pytest.mark.parametrize("product", ["GASOLINE", "DISTILLATE"])
def test_the_inputs_are_what_eia_published(repo, answers, product):
    """Read a flow straight from the dataset, and check each region's balance."""
    a = answers[product]
    period = pd.Timestamp(a["period"])
    balances = B.get_balance(repo, product, "P1", "M").values.loc[period]
    east = next(r for r in a["regions"] if r["id"] == "P1")
    assert east["demand"]["value"] == pytest.approx(balances["product_supplied"]) and east["imports"]["value"] == pytest.approx(balances["imports"])
    held = sum(h["volume"]["value"] for h in a["held"] if h["id"].endswith(">P1"))
    assert sum(f["actual"]["value"] or 0 for f in a["flows"] if f["kind"] == "import" and f["destination"]["id"] == "P1") + held == pytest.approx(balances["imports"], abs=0.1)
    if product == "DISTILLATE":
        s = repo.get("M.move_pipeline.DISTILLATE.P1.P3")
        flow = next(f for f in a["flows"] if f["id"] == PIPE)
        window = s[(s.index <= period) & (s.index > period - pd.offsets.MonthEnd(60))]
        assert flow["actual"]["value"] == pytest.approx(s[period]) and flow["actual"]["data_class"] == "REPORTED" and flow["actual"]["ref"] == f"series:M.move_pipeline.DISTILLATE.P1.P3@{a['period']}"
        assert flow["highest"]["value"] == pytest.approx(window.max()) and pd.Timestamp(flow["highest"]["period"]) == window.idxmax()


@pytest.mark.data
def test_every_figure_says_what_kind_it_is(answers):
    for a in answers.values():
        for f in a["flows"]:
            assert f["optimised"]["data_class"] == "SCENARIO" and f["change"]["data_class"] == "SCENARIO"
            assert f["actual"]["data_class"] in ({"UNAVAILABLE"} if f["actual"]["value"] is None else {"REPORTED", "DERIVED"})
            assert "not a capacity" in f["limit_text"] if f["limit_basis"] == "highest" else f["capacity"]["source_ids"]
            assert all(x["value"] is None and x["data_class"] == "UNAVAILABLE" for x in f["lines"] if x["basis"] == "No public figure")
            assert f["cost"]["value"] == pytest.approx(sum(x["value"] for x in f["lines"] if x["value"] is not None))
            assert f["cost_low"] <= f["cost_mid"] <= f["cost_high"]
        assert all(r["one_more"]["value"]["data_class"] == "SCENARIO" for r in a["regions"])
        assert "not market prices" in a["shadow_note"] and "not a mistake by the market" in a["statement"]
        assert "one pool" in next(x["text"] for x in a["reasons"] if x["id"] == "quality")                                  # the network checks no grade, and says so
        assert {x["id"] for x in a["levers"]} == {"stocks", "exports", "output", "unmet"}


@pytest.mark.data
def test_the_network_starts_from_the_three_public_prices(repo, answers):
    for product, public in (("GASOLINE", {"P1": "GASOLINE_NYH", "P3": "GASOLINE_USGC", "P5": "GASOLINE_LA"}), ("ULSD", {"P1": "ULSD_NYH", "P3": "ULSD_USGC", "P5": "DIESEL_LA"}), ("JET", {"P3": "JET_USGC"})):
        a = answers[product]
        prices, end = {x["id"]: x for x in a["prices"]}, pd.Timestamp(a["period"])
        assert list(prices)[:5] == list(PADDS) and {x["id"] for x in a["prices"] if x["kind"] == "origin"} == {f["origin"]["id"] for f in a["flows"] if f["kind"] == "import"}
        gulf = prices["P3"]["price"]["value"]
        for r in PADDS:
            x = prices[r]
            if r in public:
                days = P.price(repo, public[r], "$/bbl")
                assert x["price"]["value"] == pytest.approx(days[(days.index > end - pd.offsets.MonthEnd(1)) & (days.index <= end)].mean()) and x["basis"] == "Public source" and x["price"]["data_class"] == "DERIVED"
            else:
                assert x["price"]["value"] == pytest.approx(gulf) and x["basis"] == "Hypothetical example" and x["price"]["data_class"] == "SCENARIO" and "no public price" in x["price"]["note"]
        less = 0 if product == "JET" else 5.88
        assert (a["fuel_credits"] is None) == (product == "JET")
        assert all(x["price"]["value"] == pytest.approx(gulf - less) and x["basis"] == "Hypothetical example" for x in a["prices"] if x["kind"] == "origin")


@pytest.mark.data
def test_each_trip_stands_beside_the_published_price_gap(answers):
    a = answers["DISTILLATE"]
    prices, flow = {x["id"]: x["price"]["value"] for x in a["prices"]}, {f["id"]: f for f in a["flows"]}
    pipe, ship = flow[PIPE], flow[EUROPE]
    gap, sea = prices["P1"] - prices["P3"], flow["P3>P5:marine"]
    assert pipe["market"]["gap"]["value"] == pytest.approx(gap) and sea["market"]["margin"]["value"] == pytest.approx(prices["P5"] - prices["P3"] - sea["trip_cost"])         # Houston to Los Angeles joins both prices
    below = ship["market"]["buy_below"]["value"]                          # at this price the barrel lands at the New York Harbor price, credits and all
    grows = sum(x["value"] for x in ship["lines"] if x["id"] in {"loss", "insurance", "harbor_fee", "interest"}) / a["cargo_value"]["value"]
    fixed = sum(x["value"] for x in ship["lines"] if x["value"] is not None and x["id"] not in {"loss", "insurance", "harbor_fee", "interest", "origin"})
    assert below * (1 + grows) + fixed == pytest.approx(prices["P1"]) and ship["market"]["buy_below_gulf"]["value"] == pytest.approx(below - prices["P3"])
    assert flow["P3>P2:pipeline"]["market"] is None                       # the Midwest has no public price, so there is nothing to compare
    assert all(f["market"] is None or f["market"]["text"].endswith(".") for f in a["flows"])


@pytest.mark.data
def test_a_price_gap_is_judged_only_by_a_trip_that_joins_the_two_places(answers):
    """The model prices Colonial to Greensboro and the East Line from El Paso to Phoenix. New York's and Los Angeles' prices are for neither."""
    a, b = answers["DISTILLATE"], L.book()
    prices, flow = {x["id"]: x["price"]["value"] for x in a["prices"]}, {f["id"]: f for f in a["flows"]}
    gulf, gap, fee = prices["P3"], prices["P1"] - prices["P3"], lambda id_: b.handling[id_]["value"]["mid"]
    for id_, trip in ((PIPE, "P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN"), (SHIP, "P3-P1-SHIP-HOUSTON-NEWYORK-JA")):
        market, r = flow[id_]["market"], b.routes[trip]
        cost = r.cost.span.mid + gulf * fee("interest_in_transit") / 100 * r.days.span.mid / 365                                                    # tariff or freight, and interest. The rest are fees
        cost += r.loss["usd_per_bbl"] if id_ == PIPE else fee("terminal_pipe_to_vessel_gulf") + gulf * (r.loss["pct"] + fee("insurance_marine") + fee("harbor_maintenance_fee")) / 100
        assert market["margin"]["value"] == pytest.approx(gap - cost, abs=1e-6) and cost > flow[id_]["trip_cost"] + 0.5
        assert "The trip between the two, Houston, TX to" in market["text"] and "in New York Harbor than on the Gulf Coast" in market["text"]
    line = flow["P3>P5:pipeline"]["market"]
    assert line["margin"] is None and line["gap"]["value"] == pytest.approx(prices["P5"] - gulf) and "runs from El Paso, TX to Phoenix, AZ" in line["text"] and "cannot say whether the gap paid" in line["text"]
    canada = flow["TR:Western Canada>P5"]["market"]                        # to San Francisco
    assert canada["buy_below"] is None and "ends in San Francisco, CA, and no public price is for that place" in canada["text"]
    assert "from Saint John, New Brunswick to New York Harbor" in flow[CANADA]["market"]["text"]


@pytest.mark.data
def test_a_blend_is_not_called_the_tariff_of_one_trip(answers):
    """The file prices the corridor from the Gulf to the East as a mix of Linden and Greensboro. The page called that $2.34 the cost to Greensboro, whose tariff is $1.67."""
    b, flow = L.book(), {f["id"]: f for f in answers["DISTILLATE"]["flows"]}
    for f in flow.values():
        own = next(x for x in f["lines"] if x["id"] == "transport")["value"]
        named = [r for r in b.routes.values() if f["trip"].startswith(f"The cost is for a typical trip: {b.place_name(r.origin)} to {b.place_name(r.destination)}") and r.mode == f["mode"]]
        assert ("blend for the whole corridor" in f["trip"]) == (not named), f["id"]
        assert not named or any(r.cost.span.mid == pytest.approx(own) for r in named), f["id"]             # the trip that the text names costs what the line says
    assert b.mode("P3", "P1", "pipeline")["defaults"][0]["cost"]["method"] in flow[PIPE]["trip"] and "blend" in flow["P3>P5:pipeline"]["trip"] and "blend" not in flow[SHIP]["trip"]


@pytest.mark.data
def test_a_typed_price_counts_for_the_whole_region_and_makes_the_gap_an_assumption(repo):
    mine = R.optimise(repo, "DISTILLATE", settings=M.Settings(prices=(("P1", 220.0), ("P3", 210.0))))
    pipe = next(f for f in mine["flows"] if f["id"] == PIPE)
    assert pipe["market"]["gap"]["value"] == pytest.approx(10) and pipe["market"]["gap"]["data_class"] is DataClass.SCENARIO
    assert pipe["market"]["margin"]["value"] == pytest.approx(10 - pipe["trip_cost"]) and "on the East Coast than on the Gulf Coast. The trip cost" in pipe["market"]["text"]


@pytest.mark.data
@pytest.mark.parametrize("product, at", [("GASOLINE", "2026-04"), ("GASOLINE", "2024-06"), ("DISTILLATE", "2023-01")])
def test_no_region_imports_more_than_its_highest_month(repo, product, at):
    """In April 2026 the model once brought 282.7 kb/d of gasoline to the West Coast, although its own rule named 275.2 as the most."""
    m = N.month(repo, product, at)
    p = M.build(m)
    s = M.solve(p)
    for r in PADDS:
        chosen = sum(float(v) for c, v in zip(p.columns, s.x) if c.arc and c.arc.kind == "import" and c.arc.destination == r)
        assert chosen + M.held_imports(m, r) <= max(m.regions[r].imports_high, m.regions[r].lines["imports"]["value"] or 0.0) + 0.05, r
    assert any(M.held_imports(m, r) > 1 for r in PADDS)


@pytest.mark.data
def test_the_reader_hears_when_the_costs_are_months_newer_than_the_flows(repo):
    collected = pd.Timestamp(L.book().as_of)
    newer = lambda at: any("Freight in" in n and "was different" in n for n in N.month(repo, "JET", at).notes)
    assert newer(f"{collected - pd.DateOffset(months=6):%Y-%m}") and not newer(f"{collected - pd.DateOffset(months=3):%Y-%m}")


@pytest.mark.data
def test_prices_and_credits_are_part_of_the_what_if_table(repo, answers):
    cases = {p: {c["id"] for c in a["sensitivity"]} for p, a in answers.items()}
    assert all("overseas_down" in c for c in cases.values()) and "credits_up" in cases["GASOLINE"] and "credits_up" not in cases["JET"]
    dear = next(c for c in answers["GASOLINE"]["sensitivity"] if c["id"] == "credits_up")
    moved = sum(f["optimised"]["value"] for f in answers["GASOLINE"]["flows"] if f["kind"] == "import")
    assert dear["change"]["value"] == pytest.approx(0.5 * 5.88 * moved * answers["GASOLINE"]["days"] / 1000, rel=1e-6) and dear["text"].startswith("No flow changes. Every import pays the same credits")
    mine = R.optimise(repo, "GASOLINE", settings=M.Settings(prices=(("TR:Northwest Europe", 100.0), ("P2", 150.0))))
    europe = next(f for f in mine["flows"] if f["id"] == EUROPE)
    assert europe["cost"]["data_class"] is DataClass.SCENARIO and next(x for x in europe["lines"] if x["id"] == "origin")["basis"] == "Your figure" and "your price for the origin" in europe["market"]["text"]
    assert next(f for f in mine["flows"] if f["id"] == "P3>P2:pipeline")["market"]["gap"] is not None                    # a price typed for the Midwest makes the comparison possible


@pytest.mark.data
def test_the_reasons_add_up_to_the_saving(answers):
    for a in answers.values():
        parts = [x["amount"]["value"] for x in a["reasons"] if x["part_of_gap"]]
        assert sum(parts) == pytest.approx(a["totals"]["saving"]["value"], abs=0.01)
        assert a["totals"]["saving"]["value"] >= 0 and {"contracts", "quality", "limits"} <= {x["id"] for x in a["reasons"]}
        for x in a["reasons"]:                                                                  # the model measures a change, not a cause, and the text has to say so
            assert x["part_of_gap"] == ("The amount is what the model saves by changing" in x["text"])


def test_a_negative_amount_carries_a_true_minus_sign():
    assert (R._money(-0.974), R._money(0.0), R._money(1234.5)) == ("−$0.97", "$0.00", "$1,234.50")


@pytest.mark.data
def test_a_date_before_every_price_says_so_in_a_whole_sentence(repo):
    with pytest.raises(LookupError, match=r"price starts later\. Choose a later month\."):
        R.optimise(repo.view("1995-03-31"), "DISTILLATE")


@pytest.mark.data
def test_every_change_shows_the_figure_it_replaced(repo, answers):
    base = answers["DISTILLATE"]
    flow = lambda a, id_: next(f for f in a["flows"] if f["id"] == id_)
    empty = {"cost": None, "limit": None, "minimum": None}
    assert all(f["usual"] == empty for f in base["flows"]) and all(x["usual"] is None for x in (*base["prices"], *base["levers"], base["fuel_credits"]))
    s = M.Settings(edits=(M.Edit(PIPE, 9.0, 500.0, 100.0), M.Edit(EUROPE, limit=300.0)), prices=(("P4", 214.0),), credits=3.0, stocks=44.0)
    a = R.optimise(repo, "DISTILLATE", settings=s)
    was = flow(base, PIPE)
    assert flow(a, PIPE)["usual"] == {"cost": pytest.approx(was["trip_cost"]), "limit": pytest.approx(was["limit"]["value"]), "minimum": was["minimum"]["value"]}
    assert flow(a, EUROPE)["usual"] == empty | {"limit": pytest.approx(flow(base, EUROPE)["limit"]["value"])}
    by_id = lambda rows: {x["id"]: x for x in rows}
    prices, levers, start = by_id(a["prices"]), by_id(a["levers"]), by_id(base["prices"])
    assert prices["P4"]["price"]["value"] == 214 and prices["P4"]["usual"] == start["P4"]["price"]["value"] and prices["P1"]["usual"] is None
    assert levers["stocks"]["cost"]["value"] == 44 and levers["stocks"]["usual"] == by_id(base["levers"])["stocks"]["cost"]["value"] and levers["exports"]["usual"] is None
    assert a["fuel_credits"]["value"] == 3 and a["fuel_credits"]["usual"] == pytest.approx(base["fuel_credits"]["value"])


@pytest.mark.data
def test_a_change_in_demand_has_a_price_of_its_own(repo):
    base, more = R.optimise(repo, "DISTILLATE"), R.optimise(repo, "DISTILLATE", settings=M.Settings(demand=(("P1", 100.0),)))
    t = more["totals"]
    assert t["saving"] is None and t["demand_cost"]["value"] == pytest.approx(t["optimised"]["value"] - base["totals"]["optimised"]["value"])
    assert t["demand_per_bbl"]["value"] == pytest.approx(t["demand_cost"]["value"] * 1e6 / (100_000 * more["days"]))
    first = next(r for r in base["regions"] if r["id"] == "P1")["one_more"]["one_less"]["value"]
    assert t["demand_per_bbl"]["value"] >= first - 1e-6             # each extra barrel costs at least as much as the one before it
    assert "100 kb/d more demand on the East Coast" in more["headline"]


@pytest.mark.data
def test_a_total_below_zero_is_not_called_as_cheap_as_can_be(repo):
    """Barrels from Canada at $55 under the Gulf Coast make the whole month cost less than nothing against that price. The headline then
    said that the month was as cheap as the model could make it, beside a large saving."""
    cheap = (("TR:Eastern Canada", N.month(repo, "DISTILLATE", "2026-09").value - 55.0),)
    a = R.optimise(repo, "DISTILLATE", "2026-09", M.Settings(prices=cheap))
    t, text = a["totals"], a["headline"]
    assert t["actual"]["value"] < 0 and t["optimised"]["value"] < 0 and t["saving"]["value"] > 1 and t["saving_pct"] is None
    assert "about as cheaply" not in text and f"−${-t['actual']['value']:,.1f} million" in text and f"${t['saving']['value']:,.1f} million less" in text and "below the Gulf Coast price than their trips cost" in text
    for settings in (M.Settings(prices=cheap, demand=(("P1", 50.0),)), M.Settings(prices=cheap, edits=(M.Edit("TR:Eastern Canada>P1", None, 20.0, None),))):
        assert "$-" not in R.optimise(repo, "DISTILLATE", "2026-09", settings)["headline"]
    usual = R.optimise(repo, "DISTILLATE", "2026-09")
    assert f"{usual['totals']['saving_pct']:.1f}% less" in usual["headline"] and "below zero" not in usual["headline"]


@pytest.mark.data
def test_the_headline_names_a_cost_that_rests_on_assumptions(repo):
    """400 kb/d less demand in the East raises the total. The Gulf Coast has to store the barrels, at a cost that BARREL assumes. Moving them costs less."""
    less = R.optimise(repo, "DISTILLATE", "2026-09", M.Settings(demand=(("P1", -400.0),)))
    t = less["totals"]
    assert t["trips"]["value"] < t["actual"]["value"] and t["demand_cost"]["value"] > 0
    assert "put more into stocks" in less["headline"] and f"${t['last_resort']['value']:,.1f} million, at costs that are assumptions" in less["headline"]
    assert t["demand_per_bbl"]["value"] == pytest.approx(t["demand_cost"]["value"] * 1e6 / (400_000 * less["days"]))        # a cost for each barrel of the change, so it is positive
    mine = R.optimise(repo, "DISTILLATE", "2026-09", M.Settings(demand=(("P1", -400.0),), stocks=12.0))
    assert "At the costs you set, the model also chooses to put more into stocks" in mine["headline"] and "assumptions" not in mine["headline"]
    assert "stocks" not in R.optimise(repo, "DISTILLATE", "2026-09")["headline"]


@pytest.mark.data
@pytest.mark.parametrize("settings", [M.Settings(edits=(M.Edit("P3>P1:pipeline", None, 300.0),)), M.Settings(demand=(("P1", -400.0),))])
def test_no_reason_claims_a_part_of_a_saving_that_does_not_exist(repo, settings):
    """The month does not fit these limits, or this demand. Before, one reason showed $217 million of a gap of minus $76 million."""
    a = R.optimise(repo, "DISTILLATE", "2026-09", settings)
    assert a["totals"]["saving"] is None or a["totals"]["saving"]["value"] < 0
    assert a["reasons"] and not any(x["part_of_gap"] or "The amount is" in x["text"] for x in a["reasons"])


@pytest.mark.data
def test_a_limit_that_rules_out_the_month_is_not_called_a_saving(repo):
    a = R.optimise(repo, "DISTILLATE", settings=M.Settings(edits=(M.Edit(PIPE, limit=300.0),)))
    assert a["totals"]["saving"]["value"] < 0 and a["headline"].startswith("With your limits") and a["statement"] == R.DEARER
    assert next(c for c in a["checks"] if c["id"] == "actual")["passed"] is None and a["verified"]


@pytest.mark.data
def test_the_past_is_seen_as_it_was(repo):
    view = repo.view("2024-06-15")
    a = R.assumptions(view, "DISTILLATE")
    assert a["period"] <= "2024-04-30" and a["last_month"] == a["period"]
    assert any("nobody had them" in n for n in a["notes"])              # the costs are newer than the view, and the answer says so
    assert all(f["highest"]["period"] <= a["period"] for f in a["flows"])
    price = P.price(view, "ULSD_USGC", "$/bbl")
    assert a["cargo_value"]["value"] == pytest.approx(price[(price.index <= a["period"]) & (price.index > pd.Timestamp(a["period"]) - pd.offsets.MonthEnd(1))].mean())


@pytest.mark.data
@pytest.mark.parametrize("how", ["noise", "missing"])
def test_nothing_published_later_changes_a_past_answer(repo, how):
    """Every figure that came out after the day is changed or taken away. The copy starts with nothing remembered, so an old answer cannot hide a leak."""
    def plain(r, product: str) -> dict:
        return json.loads(json.dumps({k: v for k, v in R.optimise(r, product).items() if k != "solve_ms"}, default=str))

    view = repo.view("2024-06-15")
    later = later_repo(repo, view.as_of, how)
    for product in ("DISTILLATE", "GASOLINE"):
        assert plain(later.view("2024-06-15"), product) == plain(view, product)
    if how == "noise":
        assert plain(later, "DISTILLATE") != plain(repo, "DISTILLATE")                     # the control: seen from today, the same copy gives another answer


@pytest.mark.data
def test_remarks_about_today_stay_out_of_a_past_view(repo, answers):
    """The logistics file describes corridors as they are now, for example that Iran closed Hormuz in March 2026."""
    past = R.optimise(repo.view("2024-06-15"), "GASOLINE")
    assert {f["about"] for f in past["flows"]} == {""} and any(f["about"] for f in answers["GASOLINE"]["flows"])
    assert not [f["why"] for f in past["flows"] if "serves particular places" in f["why"] or "2026" in f["why"]]
    assert any("serves particular places" in f["why"] for f in answers["GASOLINE"]["flows"])


@pytest.mark.data
def test_ships_between_us_ports_are_us_ships_unless_the_waiver_covered_the_month(repo):
    """In February 2025 only a US ship could take gasoline from Houston to Los Angeles. In June 2026 a foreign one could, for less."""
    ship = lambda at: next(a for a in N.month(repo, "GASOLINE", at).arcs if a.id == "P3>P5:marine").route
    before, during = ship("2025-02"), ship("2026-06")
    assert (before.flag, during.flag) == ("jones_act", "waiver") and before.cost.span.mid > during.cost.span.mid
    # The file has no cost for a US ship from New York to Los Angeles, so the model leaves that flow as it was.
    old = N.month(repo, "GASOLINE", "2020-12")
    assert "P1>P5:marine" not in {a.id for a in old.arcs} and next(h for h in old.held if h.id == "P1>P5:marine").volume > 0


@pytest.mark.data
def test_a_full_date_stands_for_its_month(repo):
    assert N.month(repo, "JET", "2026-06-15").period == N.month(repo, "JET", "2026-06").period == pd.Timestamp("2026-06-30")
    assert any("January 2031" in n for n in R.assumptions(repo, "JET", "2031-01-15")["notes"])
    for text in ("June", "0001-01", "2026-13", "06-2026"):
        with pytest.raises(ValueError, match="Write the month as YYYY-MM"):
            N.month(repo, "JET", text)


@pytest.mark.data
def test_months_and_products_the_model_cannot_do_are_refused(repo):
    with pytest.raises(ValueError, match="covers gasoline, distillate, ULSD and jet fuel"):
        N.month(repo, "CRUDE")
    with pytest.raises(LookupError, match="Choose a later month"):
        N.month(repo, "ULSD", "2005-01")
    late = R.assumptions(repo, "JET", "2031-01")
    assert late["period"] == late["last_month"] and any("January 2031" in n for n in late["notes"])


# ---------------------------------------------------------------------------
# The reference file
# ---------------------------------------------------------------------------
def test_every_cost_has_a_label_and_a_reason():
    b = L.book()
    lanes = [x for (o, d), c in b._corridors.items() for m in c["modes"] for p in ("GASOLINE", "DISTILLATE", "JET") if (x := b.lane(o, d, m["mode"], p)) is not None]
    assert len(lanes) > 50
    for r in lanes:
        lines = L.trip_lines(b, r, "DISTILLATE")
        assert len({x.id for x in lines}) == len(lines)
        for x in lines:
            assert x.basis in L.CLASS and x.how, (r.id, x.id)
            assert x.source_ids or x.basis in {"assumption", "none"}, (r.id, x.id)
            assert all(i in b.sources for i in x.source_ids)
            assert x.value(100, "low") <= x.value(100, "mid") <= x.value(100, "high")


def test_a_cost_nobody_publishes_is_left_out_and_not_counted_as_zero():
    known, gap = L.CostLine("transport", "transport", "Freight", "source", L.Span.flat(3)), L.missing_line("dock", "terminal", "Loading", "No public figure.")
    assert L.total([known, gap], 100) == 3 and not gap.known and gap.data_class is DataClass.UNAVAILABLE
    row = R.cost_line(gap, 100)
    assert row["value"] is None and row["data_class"] is DataClass.UNAVAILABLE and row["basis"] == "No public figure"


def test_one_assumption_makes_a_total_an_assumption():
    line = lambda basis: L.CostLine("x", "other", "x", basis)
    assert L.weakest([line("tariff"), line("derived")]) is DataClass.DERIVED and L.weakest([line("tariff"), line("assumption")]) is DataClass.SCENARIO
    assert L.weakest([line("tariff"), line("none")]) is DataClass.DERIVED


def test_places_that_pay_no_duty_are_named_in_the_reference_note():
    """The list of duty-free loading ports is kept in code, so it has to agree with the note in the file."""
    b = L.book()
    notes = " ".join(str(v) for k in ("duty_distillate", "duty_gasoline_jet") for v in b.handling[k].values())
    for place, country in L.DUTY_FREE.items():
        assert place in b.places and (country in notes or {"South Korea": "Korea"}.get(country, country) in notes), country
    paying = {r.origin for r in b.routes.values() if r.imported} - set(L.DUTY_FREE)
    assert paying                                       # Rotterdam and others still pay


def test_costs_that_barrel_extends_to_other_voyages_are_called_assumptions():
    """Argus gives the loss and the insurance for voyages to South America. No voyage here goes there."""
    b = L.book()
    lines = {x.id: x for x in L.trip_lines(b, b.routes["NWE-P1-SHIP-ROTTERDAM-NEWYORK"], "ULSD")}
    for id_ in ("loss", "insurance"):
        assert lines[id_].basis == "assumption" and lines[id_].data_class is DataClass.SCENARIO and "BARREL's choice" in lines[id_].how and lines[id_].source_ids
    assert "war-risk cover is not included" in lines["insurance"].how
    pipe = {x.id: x for x in L.trip_lines(b, b.routes["P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN"], "ULSD")}
    assert pipe["loss"].basis == "tariff" and pipe["loss"].data_class is DataClass.REPORTED


def test_a_loading_fee_applies_only_to_the_products_it_is_published_for():
    """Argus gives San Francisco's fee for gasoline and ULSD, and none for jet fuel."""
    b = L.book()
    fee = lambda product: next(x for x in L.trip_lines(b, b.routes["P5-P5-SHIP-SANFRANCISCO-LOSANGELES-JA"], product) if x.id == "dock")
    assert fee("GASOLINE").value(100) == fee("ULSD").value(100) == pytest.approx(0.63) and not fee("JET").known


def test_goods_from_a_trade_partner_are_free_of_duty_only_under_its_rules():
    b = L.book()
    free = next(x for x in L.trip_lines(b, b.routes["CAE-P1-SHIP-SAINTJOHN-NEWYORK"], "ULSD") if x.id == "duty")
    assert free.value(100) == 0 and "from Canada that meet the origin rules" in free.how and "Extra tariffs under other laws are not included" in free.how


def test_the_waiver_starts_on_the_date_of_its_notice():
    b, end = L.book(), L.book().waiver_end
    assert L.WAIVER_FROM == date(2026, 3, 17) and "March 17, 2026" in b.sources["CBP_JONES_2026"]["title"]
    after = (end.replace(day=1) + timedelta(days=62)).replace(day=1) - timedelta(days=1)                                  # the last day of the month after the waiver ends
    assert not b.waiver_in(date(2026, 2, 28)) and b.waiver_in(date(2026, 3, 31)) and b.waiver_in(end) and not b.waiver_in(after)


def test_interest_grows_with_time_and_price():
    b = L.book()
    line = L.interest_line(b, L.Span.flat(36.5))
    rate = b.handling["interest_in_transit"]["value"]["mid"]
    assert line.value(100) == pytest.approx(100 * rate / 100 * 36.5 / 365) and line.value(200) == pytest.approx(2 * line.value(100))


def test_a_figure_published_after_the_view_is_hidden():
    assert L.published_by("2024-05", date(2024, 6, 1)) and not L.published_by("2024-05", date(2024, 4, 30))
    assert not L.published_by("2024-05", date(2024, 5, 30)) and L.published_by("2024-05", date(2024, 5, 31))              # "May" can mean any day of May
    assert not L.published_by("2024", date(2024, 12, 30)) and L.published_by("2024", date(2024, 12, 31)) and L.published_by("2024-05-07", date(2024, 5, 7))
    assert L.published_by(None, date(2000, 1, 1)) and L.published_by("2030-01-01", None) and not L.published_by("2019-01 and 2024-05", date(2020, 1, 1))


def test_units_are_consistent():
    """1 kb/d at $1 a barrel is one thousand dollars a day, and 100 kb/d for 14 days is 1.4 million barrels."""
    m = paper(arc(PIPE, 1, 1, 1))
    assert M.solve(M.build(m)).cost == pytest.approx(1.0) and R.million(1000.0, m) == pytest.approx(30.0)
    assert 100 * 14 / 1000 == pytest.approx(1.4)
    assert np.isclose(D.num(1.0), 1.0)
