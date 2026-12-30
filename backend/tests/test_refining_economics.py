"""The money of a refinery: a calculation by hand, costs that stay, prices that are published or say that they are not."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest
from refining_data import FLAT, market_repo, stored_inputs_in

from barrel.analytics import pricing
from barrel.refining import calibration as C
from barrel.refining import directory as D
from barrel.refining import economics as E
from barrel.refining import inputs as I
from barrel.refining import process as P
from barrel.refining.economics import Edits
from barrel.refining.process import Plant, Settings

near = lambda x, **kw: pytest.approx(x, **{"abs": 1e-9, "rel": 1e-9, **kw})
GULF = Plant.of_type("conversion", 100.0, "P3")
PADDS = ("P1", "P2", "P3", "P4", "P5")
FREE = Edits(credits=0.0)       # no renewable fuel credits, for tests of the other costs


@pytest.fixture
def flat(make_repo, monkeypatch, tmp_path):
    """A market in which no price moves, without EIA's stored crude cost."""
    stored_inputs_in(monkeypatch, tmp_path)
    return market_repo(make_repo)


# ---------------------------------------------------------------------------
# By hand
# ---------------------------------------------------------------------------
def test_margin_matches_a_hand_calculation(flat):
    """100 kb/d of capacity at 90%. Dollars a barrel: gasoline 84, jet 100.80, diesel 105, Brent 75, propane 33.60, WTI 70. Forty-two gallons a barrel."""
    e = E.evaluate(flat, GULF)
    made, crude = e.run.products, e.run.balance.feed
    assert crude == near(90.0)
    credit = E.usual_credit(flat)[0].value                                                      # the prices of gasoline and diesel hold it, and so does a part of each price that rests on them
    worth = (made["GASOLINE"] * 84 + made["JET"] * 100.8 + made["DISTILLATE"] * 105 + made["RESID"] * 67.5 + made["LPG"] * 33.6 + made["PETCHEM_NAPHTHA"] * 0.9 * (84 - credit) + made["ASPHALT"] * 75 + made["COKE"] * 16
             + made["OTHER"] * 33.75 + made["GASOIL_SALES"] * (35 + (84 - credit) / 4 + (105 - credit) / 4))
    way = E.usual_route("P3").cost.span.mid
    cost = P.library().raw["operating_costs"]["defaults"]["cash_operating_cost_by_archetype"]["conversion"]["mid"]
    assert sum(e.run.purchased[f] for f in P.FEEDS if f != "hydrogen") == 0                     # a type buys nothing until you set it
    day = e.now.day                                                                             # thousand dollars a day
    assert day["product_worth"] == near(worth) and day["crude"] == near(90 * 70) and day["transport"] == near(90 * way)
    owed = credit * (made["GASOLINE"] + made["DISTILLATE"])                                     # refiners owe no credits for jet fuel
    assert day["gross_margin"] == near(worth - 90 * 70 - 90 * way) and day["cash_margin"] == near(worth - 90 * 70 - 90 * way - 90 * cost - owed)
    assert day["variable_cost"] == near(90 * cost * 0.25 + owed) and day["variable_cost"] + day["fixed_cost"] == near(90 * cost + owed) and day["credits"] == near(owed)            # a quarter moves with throughput
    assert e.now.per["cash_margin"] == near(day["cash_margin"] / 90) and not e.changed


def test_bought_feeds_cost_money(flat):
    """Butanes at 120% of propane. The gasoil that a plant buys costs what the gasoil that it sells would earn."""
    e = E.evaluate(flat, GULF, Settings(0.9, overrides={"buy.normal_butane": 2.0, "buy.heavy_gasoils": 1.0}))
    gasoil = 82.25 - E.usual_credit(flat)[0].value / 2
    assert e.now.day["feeds"] == near(1.8 * 33.6 * 1.2 + 0.9 * gasoil + e.run.purchased["isobutane"] * 33.6 * 1.2) and e.terms.prices.value("GASOIL_SALES") == near(gasoil) and e.changed
    assert E.total_feed(e.run) == near(90 + 1.8 + 0.9 + e.run.purchased["isobutane"])


def test_prices_turn_into_barrels_at_42_gallons(flat):
    board = E.board(flat).price
    assert board["ULSD_USGC"] == near(105.0) and board["WTI"] == 70.0 and board["PROPANE_MB"] == near(33.6) and set(board) == set(pricing.PRICES) == set(FLAT)
    assert E.book(flat, GULF).line("DISTILLATE").cents_per_gallon == near(250.0)


# ---------------------------------------------------------------------------
# Prices say what they are
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("padd", ["US", *PADDS])
def test_every_product_and_feed_has_a_price_or_a_reasoned_stand_in(padd):
    rules = E.rules(padd)
    assert set(rules) == {*P.PRODUCTS, *(E.FEED + f for f in P.FEEDS)}
    for item, r in rules.items():
        assert all(i in pricing.PRICES for i, _ in r.legs) and r.formula and r.low <= 1 <= r.high, item
        if r.proxy:
            assert len(r.reason) > 40, item                                     # a sentence, not a label
            assert ("BARREL takes that cost out" in r.reason) == (item not in E.OWES_CREDITS and abs(r.held) > 1e-9), item         # the documents print these texts
        else:
            assert [w for _, w in r.legs] == [1.0] and not r.plus and r.legs[0][0] in {"P1": ("GASOLINE_NYH", "ULSD_NYH"), "P5": ("GASOLINE_LA", "DIESEL_LA")}.get(padd, ("GASOLINE_USGC", "ULSD_USGC", "JET_USGC")), item
    published = {item for item, r in rules.items() if not r.proxy}
    assert published == {"P1": {"GASOLINE", "DISTILLATE"}, "P3": {"GASOLINE", "DISTILLATE", "JET"}, "P5": {"GASOLINE", "DISTILLATE"}}.get(padd, set())           # inland, every price is a stand-in


def test_your_price_replaces_only_its_own_line(flat):
    usual, mine = E.evaluate(flat, GULF), E.evaluate(flat, GULF, edits=Edits(prices={"GASOLINE": 100.0}))
    assert mine.now.day["product_worth"] - usual.now.day["product_worth"] == near(16 * usual.run.products["GASOLINE"]) and mine.now.day["crude"] == usual.now.day["crude"] and mine.changed
    line = mine.terms.prices.line("GASOLINE")
    assert (line.kind, line.value, line.usual) == ("yours", 100.0, near(84.0)) and mine.terms.prices.line("JET").kind == "published" and mine.terms.prices.line("RESID").kind == "proxy"
    assert mine.usual.day == usual.now.day                                      # the usual run beside it keeps the usual price


def test_your_yields_replace_the_model(flat):
    e = E.evaluate(flat, GULF, edits=Edits(yields={"GASOLINE": 50.0}))
    assert {x.id: x.kbd for x in e.now.products}["GASOLINE"] == near(45.0) and {x.id: x.kbd for x in e.now.products}["JET"] == near(e.run.products["JET"])


@pytest.mark.parametrize("edits, message", [
    (Edits(prices={"WATER": 1.0}), "no price called WATER"), (Edits(prices={"JET": 1e6}), "below 10,000"), (Edits(yields={"WATER": 1.0}), "no product called WATER"), (Edits(yields={"JET": 200.0}), "between 0% and 150%"),
    (Edits(credits=-1.0), "between 0 and 100 dollars"), (Edits(days=0), "between 1 and 252"), (Edits(variable_pct=120.0), "between 0% and 100%"), (Edits(transport=-1.0), "between 0 and 100 dollars"), (Edits(power=500.0), "between 0 and 200 cents")])
def test_impossible_edits_are_refused_with_a_reason(flat, edits, message):
    with pytest.raises(ValueError, match=message):
        E.evaluate(flat, GULF, edits=edits)


def test_a_view_without_prices_says_so(make_repo, monkeypatch, tmp_path):
    stored_inputs_in(monkeypatch, tmp_path)
    with pytest.raises(LookupError, match="no price yet for WTI"):
        E.evaluate(market_repo(make_repo).view("2023-01-01"), GULF, Settings(0.9))


# ---------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------
def test_most_cost_stays_when_the_plant_slows_down(flat):
    full, slow = E.evaluate(flat, GULF, edits=FREE).now, E.evaluate(flat, GULF, Settings(0.6), FREE).now
    assert slow.crude_kbd == near(60.0) and slow.day["fixed_cost"] == near(full.day["fixed_cost"]) and slow.day["variable_cost"] == near(full.day["variable_cost"] * 60 / 90)
    assert slow.per["fixed_cost"] == near(1.5 * full.per["fixed_cost"])         # so each barrel that is left costs more


def test_dearer_gas_adds_exactly_the_gas_that_the_plant_buys(flat):
    usual = E.evaluate(flat, GULF)
    now, use = E.energy_price(flat), E.energy_use(usual.usual_run)
    assert now.month is None and now.gas == now.gas_2025                        # this dataset has no outlook, so the prices of 2025 stand in
    dear = E.evaluate(flat, GULF, edits=Edits(gas=now.gas + 4))
    cost = lambda e: e.now.per["variable_cost"] + e.now.per["fixed_cost"]
    assert cost(dear) - cost(usual) == near(4 * use.gas) and dear.now.per["energy"] - usual.now.per["energy"] == near(4 * use.gas) and use.gas > 0
    assert dear.now.per["gross_margin"] == near(usual.now.per["gross_margin"])


def test_a_plant_with_more_units_needs_more_energy(flat):
    use = [E.energy_use(P.run(Plant.of_type(t))).gas for t in ("topping", "simple", "conversion", "complex")]
    assert use == sorted(use) and use[0] > 0


CREDITS = json.loads(E.CREDIT_FILE.read_text(encoding="utf-8"))


def test_the_cost_of_renewable_credits_is_copied_right():
    """Two companies publish the same measure. They differ by a few cents, so a slip of the pen would show. The quarters of a year also average to the year."""
    rows = {(r["first"], r["last"]): r["value"] for r in CREDITS["periods"]}
    assert all(P.library().sources[r["source_id"]]["publisher"] == "Valero Energy Corporation" for r in CREDITS["periods"]) and [str(x) for x in (3.75, 5.85, 6.14, 6.38, 6.11, 13.78, 14.36)] == [x.rstrip(".") for x in CREDITS["second_source"].split("are ")[1].replace("and ", "").replace(",", "").split()]
    pbf = dict(zip([("2024-01", "2024-12"), ("2025-01", "2025-12"), ("2025-04", "2025-06"), ("2025-07", "2025-09"), ("2025-10", "2025-12"), ("2026-04", "2026-06"), ("2026-07", "2026-09")], (3.75, 5.85, 6.14, 6.38, 6.11, 13.78, 14.36)))
    assert all(abs(rows[k] - x) <= 0.05 for k, x in pbf.items()) and (rows["2026-01", "2026-03"] + rows["2026-04", "2026-06"] + rows["2026-07", "2026-09"]) / 3 == pytest.approx(12.51, abs=0.01)


def test_credits_cost_money_for_gasoline_and_diesel_only(flat):
    """A margin without them looked twice as good as it was in 2026."""
    usual, free = E.evaluate(flat, GULF), E.evaluate(flat, GULF, edits=FREE)
    c, low, high = E.usual_credit(flat)
    assert c.months == 3 and low <= c.value <= high and usual.cost["credits"].value == c.value and usual.cost["credits"].source == c.source_id and not usual.changed and free.changed and free.cost["credits"].yours
    made = usual.run.products
    assert free.now.per["cash_margin"] - usual.now.per["cash_margin"] == near(c.value * (made["GASOLINE"] + made["DISTILLATE"]) / 90) and free.now.per["gross_margin"] == near(usual.now.per["gross_margin"])
    assert "of renewable fuel credits" in E.headline(usual) and "renewable" not in E.headline(free) and E.left_out(flat) == list(E.LEFT_OUT)
    then = flat.view("2025-12-01")              # before the first of these reports
    assert E.usual_credit(then) is None and E.costs(then, GULF)["credits"].value == 0 and "BARREL has no figure for this date" in E.costs(then, GULF)["credits"].note and E.left_out(then)[0] == E.NO_CREDIT


@pytest.mark.parametrize("plant", [*(Plant.of_type(t, 100.0, "P3") for t in ("simple", "conversion", "complex")), *(Plant.of_type("us_average", 100.0, p) for p in ("P1", "P2", "P5"))], ids=lambda p: f"{p.id}-{p.region}")
def test_dearer_credits_that_buyers_pay_change_no_margin(flat, monkeypatch, plant):
    """If the credits cost $5 more and the spot prices of gasoline and diesel rise by as much, no plant earns more or less.

    Stand-in prices once kept that cost, so a plant that sells naphtha and gasoil gained $3 a barrel from it, and the simplest plant came out as the best one.
    """
    settings = Settings(0.9, overrides={"buy.heavy_gasoils": 3.0, "buy.natural_gasoline": 1.0})
    before, (c, low, high) = E.evaluate(flat, plant, settings), E.usual_credit(flat)
    assert before.run.purchased["heavy_gasoils"] > 0 and before.run.products["PETCHEM_NAPHTHA"] + before.run.products["GASOIL_SALES"] > 0
    monkeypatch.setattr(E, "usual_credit", lambda repo: (E.replace(c, value=c.value + 5), low, high))
    after = E.evaluate(flat, plant, settings)
    dearer = E.worth(after.run, after.terms, {i: x + 5 * (i in E.HOLD_CREDITS) for i, x in E.board(flat).price.items()})
    assert dearer.per["cash_margin"] == near(before.now.per["cash_margin"], abs=1e-6) and dearer.per["credits"] > before.now.per["credits"] + 1
    for item in ("JET", "RESID", "LPG", "PETCHEM_NAPHTHA", "GASOIL_SALES", E.FEED + "natural_gasoline"):
        assert after.terms.prices.usual(item, {i: x + 5 * (i in E.HOLD_CREDITS) for i, x in E.board(flat).price.items()}) == near(before.terms.prices.usual(item)), item


def test_a_stand_in_price_says_that_it_holds_no_credits(flat):
    """The credits of the market leave the price, not those that the user sets: a refinery that EPA excuses still sells its naphtha at the same price."""
    c = E.usual_credit(flat)[0].value
    for edits in (Edits(), FREE):
        prices = E.evaluate(flat, GULF, edits=edits).terms.prices
        naphtha = prices.line("PETCHEM_NAPHTHA")
        assert naphtha.value == near(0.9 * (84 - c)) and naphtha.formula == f"90% of USGC gasoline, less ${0.9 * c:.2f} for fuel credits" and naphtha.low == near(0.8 * (84 - c)) and "BARREL takes that cost out" in naphtha.reason
        assert (prices.value("GASOLINE"), prices.value("DISTILLATE")) == (near(84.0), near(105.0)) and all("fuel credits" not in prices.line(p).formula for p in ("GASOLINE", "DISTILLATE", "JET", "RESID", "LPG", "ASPHALT", "COKE", "OTHER"))
    then = flat.view("2025-12-01")              # nobody had published the cost yet
    line = E.book(then, GULF).line("PETCHEM_NAPHTHA")
    assert line.value == near(75.6) and line.formula == "90% of USGC gasoline" and "RINs" not in line.reason and len(E.method(then)) == len(E.method(flat)) - 1 and not any("RINs" in x for x in E.method(then))


def test_the_headline_says_when_a_figure_is_yours(flat):
    said = lambda edits, settings=Settings(0.9): E.headline(E.evaluate(flat, GULF, settings, edits)).split(",")[0]
    day = pricing.day(E.board(flat).date)
    assert said(Edits()) == said(Edits(), Settings(0.7)) == f"At prices of {day}" and said(Edits(prices={"GASOLINE": 200.0})) == said(FREE) == f"At prices of {day} and with your own figures"
    assert said(Edits(days=20)) == f"At average prices of the 20 trading days to {day}"


def test_a_margin_needs_crude(flat):
    """With one percent of the crude, the bought feeds divided by it gave thousands of dollars a barrel."""
    for share in (0.0, 0.0001, 0.005):
        with pytest.raises(ValueError, match="or almost none"):
            E.evaluate(flat, GULF, Settings(0.9, availability={"CDU": share}))
    assert E.evaluate(flat, GULF, Settings(0.9, availability={"CDU": 0.5})).now.crude_kbd > 40


def test_money_puts_its_sign_first():
    assert [E.money(x) for x in (1.784, -1.784, 0.0, -0.001, 1234.5)] == ["$1.78", "-$1.78", "$0.00", "$0.00", "$1,234.50"]


# ---------------------------------------------------------------------------
# What a crude costs
# ---------------------------------------------------------------------------
BLENDS = [c for c in P.library().crudes.values() if c.get("blend_weights_pct")]


@pytest.mark.parametrize("crude", BLENDS, ids=lambda c: c["id"])
def test_the_parts_of_an_average_crude_have_the_right_gravity(crude):
    """BARREL prices each part of a mix by the gravity of an assay that stands for it. Put together, the parts must give the gravity that EIA reports."""
    parts, crudes = crude["blend_weights_pct"], P.library().crudes
    assert set(parts) <= {*E.PART_ASSAY, *E.PART_GRAVITY} and sum(parts.values()) == pytest.approx(100, abs=0.3)
    gravity = {k: E.PART_GRAVITY.get(k) or crudes[E.PART_ASSAY[k]]["api_gravity"]["mid"] for k in parts}
    density = sum(w * 141.5 / (131.5 + gravity[k]) for k, w in parts.items()) / sum(parts.values())
    assert 141.5 / density - 131.5 == pytest.approx(crude["api_gravity"]["mid"], abs=0.25)


def test_a_mix_costs_what_its_parts_cost(flat, monkeypatch):
    """A fifth of heavy crude makes a mix cheaper than its average gravity suggests. The old rule priced the mix as one light crude, so every single crude looked too cheap against it."""
    monkeypatch.setattr(E, "gravity_curve", lambda repo: ((17.0, -10.0), (22.5, -10.0), (27.5, -5.0), (32.5, 0.0)))
    crudes = P.library().crudes
    heavy, light, single = crudes["heavy_canadian"], crudes["light_sweet"], lambda g: {"api_gravity": {"mid": g}}
    mix = {"api_gravity": {"mid": 37.0}, "blend_weights_pct": {"heavy_canadian": 20.0, "light_shale": 80.0}}
    assert E.discount(flat, heavy, light) == near(-10.0) and E.discount(flat, mix, light) == near(-2.0) and E.discount(flat, heavy, mix) == near(-8.0) and E.discount(flat, mix, mix) == 0
    assert E.discount(flat, single(25.0), single(40.0)) == near(-7.5) and E.bands(mix).sum() == near(1.0)


# ---------------------------------------------------------------------------
# What moves the margin
# ---------------------------------------------------------------------------
def test_sensitivities_agree_with_a_second_market(make_repo, flat):
    """Raise one price by a dollar a barrel in the data itself and work the margin out again. Stand-in prices move with the price they rest on."""
    e = E.evaluate(flat, GULF, Settings(0.9, overrides={"buy.heavy_gasoils": 3.0}))
    found = {x.id: x for x in E.sensitivities(flat, e.run, e.terms)}
    for i in ("WTI", "BRENT", "GASOLINE_USGC", "ULSD_USGC", "JET_USGC", "PROPANE_MB"):
        up = market_repo(make_repo, **{i: FLAT[i] + (1 if i in ("WTI", "BRENT") else 1 / 42)})
        higher = E.evaluate(up, GULF, Settings(0.9, overrides={"buy.heavy_gasoils": 3.0}))
        assert higher.now.per["gross_margin"] - e.now.per["gross_margin"] == near(found[i].per_dollar, abs=1e-6), i
    assert found["WTI"].per_dollar < -1 and found["ULSD_USGC"].per_dollar > 0 and "Crude oil" in [E.item_name(x) for x in found["WTI"].follows]
    assert "GASOLINE_NYH" not in found and "COKE" not in found                  # nothing on the Gulf Coast rests on the first price, and this plant has no coker
    big = E.evaluate(flat, Plant.of_type("complex", 100.0, "P3"))
    coke = next(x for x in E.sensitivities(flat, big.run, big.terms) if x.id == "COKE")
    assert coke.usual_move is None and coke.per_dollar == near(big.run.products["COKE"] / big.run.balance.feed)              # a fixed price has no usual move


def test_at_the_break_even_cost_of_crude_nothing_is_left(flat):
    e = E.evaluate(flat, GULF)
    assert E.evaluate(flat, GULF, edits=Edits(prices={E.CRUDE: e.break_even - e.terms.transport})).now.per["cash_margin"] == near(0.0, abs=1e-6)


def test_the_range_of_the_stand_ins_holds_the_result(flat):
    e = E.evaluate(flat, GULF)
    x, now = E.proxy_range(e.run, e.terms), e.now.per["cash_margin"]
    assert x.low <= now <= x.high and x.low < x.high
    resting = sum(e.run.products[p] * e.terms.prices.value(p) for p in ("RESID", "LPG", "PETCHEM_NAPHTHA", "ASPHALT", "COKE", "OTHER", "GASOIL_SALES"))
    assert x.share == near(100 * resting / e.now.day["product_worth"])


def test_the_history_of_a_flat_market_is_flat(flat):
    e = E.evaluate(flat, GULF)
    past, rule = E.history(flat, e.run, e.terms.prices), e.terms.prices.rule
    held = sum(rule[p].credit * x for p, x in e.run.products.items()) / 90                      # the past keeps the cost of credits in every price
    assert held > 0 and len(past.months) == 36 and np.allclose(past.margin, e.now.per["product_worth"] + held - 70 - e.now.per["feeds"])          # without EIA's crude cost, WTI alone stands in for the past


@pytest.mark.parametrize("edits, share", [(Edits(prices={"GASOLINE": 200.0}), 100.0), (Edits(prices={"GASOLINE": 10.0}), 0.0), (Edits(transport=60.0), 0.0), (Edits(prices={E.CRUDE: 20.0}), 100.0), (Edits(yields={"COKE": 0.0}), 0.0)])
def test_the_margin_on_the_screen_is_the_one_compared_with_the_past(flat, edits, share):
    """The share once ignored the user's own figures, so a margin of $6 was "higher than in 79% of the months"."""
    e = E.evaluate(flat, GULF, edits=edits)
    past = E.history(flat, e.run, e.terms.prices, e.now.per["gross_margin"], e.edits)
    assert past.percentile == share == near(100 * np.mean(np.array(past.margin) < e.now.per["gross_margin"])) and E.history(flat, e.run, e.terms.prices).percentile is None


def test_the_past_uses_your_yields_too(flat):
    mine = E.evaluate(flat, GULF, edits=Edits(yields={"GASOLINE": 10.0}))
    margin = lambda edits: E.history(flat, mine.run, mine.terms.prices, edits=edits).margin[0]
    assert margin(Edits()) - margin(mine.edits) == near((100 * mine.run.products["GASOLINE"] / 90 - 10) / 100 * 84)


def test_a_crude_is_worth_what_it_adds_against_the_usual_one(flat):
    e = E.evaluate(flat, GULF)
    rows = {x.id: x for x in E.crude_worths(flat, GULF, e.settings, e.terms)}
    direct = lambda c: E.worth(P.run(GULF, Settings(0.9, c)), e.terms).per["contribution_margin"]
    assert rows["light_sweet"].worth == near(direct("light_sweet") - direct(None), abs=1e-6) and rows["light_sweet"].worth > rows["heavy_canadian"].worth
    assert rows["heavy_canadian"].paid is None and rows["heavy_canadian"].margin_paid is None              # no import prices in this dataset, so no figure


# ---------------------------------------------------------------------------
# The real market
# ---------------------------------------------------------------------------
@pytest.mark.data
@pytest.mark.parametrize("padd", PADDS)
def test_the_transport_of_crude_counts_once(repo, padd):
    """EIA's refiner cost includes transport. The tariff has its own line, so it has to leave the crude line."""
    gap, way = E.crude_gap(repo, padd), E.usual_route(padd)
    rule = E.crude_rule(repo, padd)
    wti = E.board(repo).price["WTI"]
    assert way.destination_region == padd and rule.plus + wti + way.cost.span.mid == near(wti + gap.gap) and len(gap.first.strftime("%Y-%m")) == 7
    cost = I.load().get("crude_cost", padd)
    monthly = pricing.price(repo, "WTI").groupby(pricing.price(repo, "WTI").index + pd.offsets.MonthEnd(0)).mean()
    assert gap.gap == near((cost - monthly).dropna().tail(12).mean()) and gap.last == cost.index[-1] and 0 < gap.miss < 8


@pytest.mark.data
def test_a_past_view_uses_the_prices_of_its_own_day(repo):
    then = repo.view("2022-06-15")
    e = E.evaluate(then, Plant.from_region(then, "P3"))
    day, gap = e.terms.prices.board.date, E.crude_gap(then, "P3")
    assert day < pd.Timestamp("2022-06-15") and e.terms.prices.board.price["WTI"] == pricing.price(repo, "WTI")[day] and gap.last <= pd.Timestamp("2022-04-30")
    assert E.history(then, e.run, e.terms.prices).months[-1] <= pd.Timestamp("2022-06-30")


@pytest.mark.data
@pytest.mark.parametrize("region", ["US", *PADDS])
def test_the_result_adds_up_in_every_region(repo, region):
    e = E.evaluate(repo, Plant.from_region(repo, region), Settings(availability={"FCC": 0.5}))
    p = e.now.per
    assert p["gross_margin"] == near(p["product_worth"] - p["crude"] - p["transport"] - p["feeds"]) and p["cash_margin"] == near(p["gross_margin"] - p["variable_cost"] - p["fixed_cost"])
    assert p["product_worth"] == near(sum(x.per_barrel for x in e.now.products)) and p["contribution_margin"] == near(p["gross_margin"] - p["variable_cost"])
    assert 0 < p["energy"] < p["variable_cost"] + p["fixed_cost"] and e.now.day["cash_margin"] < e.usual.day["cash_margin"]                    # half a cracker less costs money every day


@pytest.mark.data
def test_the_same_crude_costs_the_same_at_every_site_of_a_padd(repo):
    """EIA reports the cost of crude by PADD. So the quality of a crude counts against the average crude of the PADD, not of the district."""
    crude = P.library().crudes["medium_sour"]
    prices = {i: E.book(repo, Plant.from_refinery(repo, i), crude).value(E.CRUDE) for i in ("baytown-tx", "chalmette-la", "big-spring-tx")}
    assert len(set(prices.values())) == 1 and next(iter(prices.values())) < E.book(repo, Plant.from_region(repo, "P3")).value(E.CRUDE)


@pytest.mark.data
def test_single_sites_together_pay_what_eia_reports_for_the_region(repo):
    """EIA's cost is the average of all sites. The old rule gave heavy sites a discount and light sites no premium, so all of them together paid $4 to $5 a barrel too little."""
    listed = D.sites(repo)
    for padd in PADDS:
        sites = [p for p in P.sites(repo).values() if p.padd == padd and listed[p.id].open and listed[p.id].idle < listed[p.id].capacity]
        size, gaps = np.array([p.calendar_kbd for p in sites]), np.array([E.book(repo, p).quality for p in sites])
        assert float(size @ gaps / size.sum()) == near(0.0, abs=0.006), padd             # each is rounded to a cent
        assert gaps.min() < -2 and gaps.max() > 1 and E.book(repo, Plant.from_region(repo, padd)).quality == 0


@pytest.mark.data
def test_crude_of_30_to_35_degrees_costs_more_than_the_average_crude(repo):
    """The proof for the rule of the parts, from EIA's own figures: importers paid more for this gravity than refiners paid for their average crude, in every year since 2016."""
    stored, lib = I.load(), P.library()
    light, cost = stored.get("landed_cost.30_to_35", "US"), stored.get("crude_cost", "US")
    gap = (light - cost).dropna()
    assert (gap[gap.index >= "2016"].groupby(gap[gap.index >= "2016"].index.year).mean() > 0.5).all()
    model = E.discount(repo, {"api_gravity": {"mid": 32.5}}, lib.crudes["us_average_2025"])
    assert 0.5 * gap.tail(12).mean() < model < 1.5 * gap.tail(12).mean()


@pytest.mark.data
def test_a_refinery_whose_owner_publishes_its_cost_uses_it(repo):
    """The average of the West Coast is twice what the refinery in Hawaii costs to run."""
    for i, report in C.owner_reports(repo).items():
        c, year = E.costs(repo, Plant.from_refinery(repo, i))["operating"], report.usual_year
        assert (c.value, c.basis, c.source) == (year.cost, "owner", report.source_id) and str(year.year) in c.note and c.low <= c.value <= c.high, i
    assert E.costs(repo, Plant.from_refinery(repo, "newcastle-wy"))["operating"].value == 8.1 and E.costs(repo, Plant.from_refinery(repo, "baytown-tx"))["operating"].basis == "assumption"
    then = repo.view("2026-01-15")
    assert E.costs(then, Plant.from_refinery(then, "kapolei-hi"))["operating"].basis == "assumption"             # the report was not out


@pytest.mark.data
def test_los_angeles_prices_are_a_stand_in_outside_california(repo):
    kind = lambda i: {p: E.book(repo, Plant.from_refinery(repo, i)).line(p).kind for p in ("GASOLINE", "DISTILLATE")}
    assert set(kind("kapolei-hi").values()) == set(kind("cherry-point-wa").values()) == {"proxy"} and set(kind("el-segundo-ca").values()) == set(kind("bayway-nj").values()) == {"published"}
    assert "Los Angeles" in E.book(repo, Plant.from_refinery(repo, "kapolei-hi")).line("GASOLINE").reason


@pytest.mark.data
@pytest.mark.parametrize("day", ["2015-03-10", "2022-06-15", "2025-06-15"])
def test_a_past_view_buys_gas_at_the_price_of_its_time(repo, day):
    """A view from before 2025 once took the gas price of 2025, and said that EIA's outlook was not in the view."""
    now, rows = E.energy_price(repo.view(day)), repo.table("steo_obs", source_series_id=[E.GAS])
    price = rows.set_index("period")["value"]
    assert now.month is not None and now.month < pd.Timestamp(day) and now.gas == price[now.month] and now.gas_2025 == pytest.approx(5.0, abs=0.1)


@pytest.mark.data
def test_the_past_of_a_heavy_plant_uses_the_crude_gaps_of_the_time(repo):
    """Heavy crude was $6 to $17 cheaper than light crude, by year. Today's gap in all years would move the whole history."""
    e = E.evaluate(repo, Plant.from_refinery(repo, "whiting-in"))
    book = e.terms.prices
    moving, fixed = (pd.Series(h.margin, index=pd.DatetimeIndex(h.months)) for h in (E.history(repo, e.run, b) for b in (book, E.replace(book, bands=()))))
    gap = (moving - fixed)[I.load().get("crude_cost", "P2").index.intersection(moving.index)]
    year = gap.groupby(gap.index.year).mean()
    assert book.quality < -2 and year[2016] < -1 and year[2020] < -1 and abs(gap.iloc[-1]) < 0.02              # the last month uses the last twelve, as the rule of today does


@pytest.mark.data
def test_the_margin_of_single_sites_is_checked_against_their_owners(repo):
    rows, said = E.against_owners(repo), E.owner_margin_text(repo)
    assert {r.refinery_id for r in rows} == set(C.owner_reports(repo)) and {r.year for r in rows} == {2024, 2025}
    gaps = [r.gap for r in rows]
    assert f"${abs(np.mean(gaps)):.2f} a barrel of feed" in said and E.money(min(gaps)) in said and E.money(max(gaps)) in said
    assert np.mean(np.abs(gaps)) < 6                # a guard: a change of the price or crude rules must not make this worse unseen
    one = next(r for r in rows if (r.refinery_id, r.year) == ("chalmette-la", 2025))
    e = E.evaluate(repo, Plant.from_refinery(repo, "chalmette-la"))
    past = E.history(repo, e.run, e.terms.prices)
    year, feed = np.mean([m for d, m in zip(past.months, past.margin) if d.year == 2025]), P.total_feed(e.run)
    made, bought = e.run.products, e.run.purchased
    owes = made["GASOLINE"] + made["DISTILLATE"] + 0.9 * made["PETCHEM_NAPHTHA"] + 0.5 * made["GASOIL_SALES"] - 0.5 * bought["heavy_gasoils"] - 0.85 * bought["natural_gasoline"] - 0.9 * bought["naphtha"]
    assert one.model == near((year * e.run.balance.feed - 5.85 * owes) / feed, abs=1e-6) and one.reported == 9.04
    assert E.owner_margin_text(repo.view("2026-01-15")) is None


@pytest.mark.data
def test_heavier_crude_was_cheaper_to_import(repo):
    curve = E.gravity_curve(repo)
    assert [g for g, _ in curve] == sorted(g for g, _ in curve) and curve[-1][1] == 0 and curve[0][1] < -3
    assert E.quality_gap(repo, 20.0, 35.0) < 0 == E.quality_gap(repo, 40.0, 35.0)                # no steady premium above 35 degrees in EIA's import prices
