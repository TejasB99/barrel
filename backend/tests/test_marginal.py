"""Where the next barrel comes from. The arithmetic on hand-made options, then the real dataset."""

import dataclasses
import json
import threading
from datetime import date, timedelta

import pandas as pd
import pytest
from later_data import later_repo

from barrel.analytics import pricing as P
from barrel.core.taxonomy import DataClass
from barrel.scenario import logistics as L
from barrel.scenario import marginal as G
from barrel.scenario import network_data as N
from barrel.scenario import specification

ULSD = G.GRADES["ULSD"]
NEED = G.Need(order_date=date(2026, 12, 1), needed_by=date(2026, 12, 31))


# ---------------------------------------------------------------------------
# One option, by hand
# ---------------------------------------------------------------------------
def option(price: float | None = 100.0, freight: float = 4.0, share: float = 0.01, travel: tuple | None = (10, 12, 15), lead: tuple = (0, 2, 5), mode: str = "pipeline", spare: float | None = 900.0,
           flag: str | None = None, shared: str = "P3>P1", id_: str = "trip", basis: str = "tariff") -> G.Option:
    route = L.Route(id_, mode, "houston", "linden", "P3", "P1", (), ("DISTILLATE",), L.Figure(L.Span.flat(freight), basis), None, None, flag)
    lines = (L.CostLine("transport", "transport", "Tariff", basis, L.Span(freight - 1, freight, freight + 2)), L.CostLine("loss", "loss", "Losses", "tariff", share=L.Span.flat(share)))
    made = None if price is None else G.Price(price, pd.Timestamp("2026-11-30"), "ULSD, Gulf Coast", "region", "ULSD", DataClass.REPORTED)
    return G.Option(id_, (route,), made, price or 100.0, lines, L.Span(*lead), None if travel is None else L.Span(*travel), L.Span(0, 0, 0),
                    G.Room(shared, 10.0, 9.0, 40.0, "2025-01-31", None if spare is None else spare / 30, "Moved 10 kb/d."), spare)


def test_a_landed_cost_is_the_price_plus_every_line():
    o = option()
    assert o.trip() == pytest.approx(4 + 0.01 * 100) and o.landed() == pytest.approx(105)
    assert o.landed("low") == pytest.approx(104) and o.landed("high") == pytest.approx(107)
    assert G.cents(105) == pytest.approx(105 * 100 / 42)                # 42 gallons in a barrel
    assert G.cents(None) is None and option(price=None).landed() is None


def test_freight_shocks_move_ships_only():
    assert option(mode="marine").landed(ship=25) == pytest.approx(106) and option(mode="pipeline").landed(ship=25) == pytest.approx(105)


def test_a_slow_trip_pays_interest_for_longer():
    """0.2% of $100 for 12 days is 20 cents. At 18 days it is 30."""
    o = option(travel=(10, 12, 18))
    pays = dataclasses.replace(o, lines=(*o.lines, L.CostLine("interest", "financing", "Interest", "assumption", share=L.Span.flat(0.002))))
    assert pays.landed(slow=True) - pays.landed() == pytest.approx(0.10) and o.landed(slow=True) == o.landed()
    typed = dataclasses.replace(o, lines=(*o.lines, L.CostLine("interest", "financing", "Interest", "yours", L.Span.flat(0.2))))
    assert typed.landed(slow=True) == typed.landed() and option(travel=None).landed(slow=True) == option(travel=None).landed()


def test_buying_at_the_break_even_price_lands_at_the_target():
    o = option()
    below = o.buy_below(110)
    assert below == pytest.approx((110 - 4) / 1.01) and below + 4 + 0.01 * below == pytest.approx(110)


@pytest.mark.parametrize("needed, status, spare", [(date(2026, 12, 21), "in_time", 6), (date(2026, 12, 20), "at_risk", 5), (date(2026, 12, 15), "at_risk", 0), (date(2026, 12, 14), "late", -1)])
def test_timing_compares_early_middle_and_late_dates_with_the_need(needed, status, spare):
    """Order on 1 December: 2 + 12 days is the 15th, 0 + 10 the 11th, 5 + 15 the 21st."""
    t = G.timing(option(), dataclasses.replace(NEED, needed_by=needed), None)
    assert (t["arrive_early"], t["arrive"], t["arrive_late"], t["load"]) == ("2026-12-11", "2026-12-15", "2026-12-21", "2026-12-03")
    assert t["status"] == status and t["spare_days"] == spare
    assert t["order_by"] == (needed - timedelta(days=14)).isoformat()


def test_a_part_of_a_day_counts_as_a_day_and_one_day_is_not_plural():
    t = G.timing(option(travel=(1, 1.5, 2), lead=(0, 0, 0)), dataclasses.replace(NEED, needed_by=date(2026, 12, 4)), None)
    assert t["arrive"] == "2026-12-03" and "1 day before you need it" in t["text"]
    assert "2 days too late" in G.timing(option(), dataclasses.replace(NEED, needed_by=date(2026, 12, 13)), None)["text"]


def test_a_trip_without_a_public_travel_time_has_no_date():
    t = G.timing(option(travel=None), NEED, None)
    assert t["status"] == "unknown" and t["arrive"] is None and t["travel_days"] is None


def test_a_foreign_ship_needs_the_waiver_on_the_day_it_loads():
    ship, clear = option(mode="marine", flag="waiver"), {"status": "not_checked", "text": ""}
    assert G.problems(ship, G.timing(ship, NEED, date(2026, 12, 3)), clear, date(2026, 12, 3)) == []
    late = G.problems(ship, G.timing(ship, NEED, date(2026, 12, 2)), clear, date(2026, 12, 2))
    assert len(late) == 1 and "Jones Act waiver covers cargoes loaded by 2 December 2026" in late[0]


def test_an_option_that_is_late_full_or_off_specification_has_a_problem():
    late, fine = dataclasses.replace(NEED, needed_by=date(2026, 12, 5)), {"status": "not_checked", "text": ""}
    assert "arrives after" in G.problems(option(), G.timing(option(), late, None), fine, None)[0]
    assert "does not support" in G.problems(option(spare=0.0), G.timing(option(), NEED, None), fine, None)[0]
    assert G.problems(option(), G.timing(option(), NEED, None), {"status": "failed", "text": "The vapor pressure is too high."}, None) == ["The vapor pressure is too high."]
    assert G.problems(option(spare=None), G.timing(option(), NEED, None), fine, None) == []            # not knowing the volume is not a problem in itself


def test_confidence_falls_with_each_weakness():
    order = {"high": 0, "medium": 1, "low": 2}
    level = lambda o, n=NEED: order[G.confidence(o, n, ULSD)["level"]]
    assert level(option()) == 0
    assert level(option(price=None)) == 1
    assert level(option(price=None, basis="assumption", mode="marine", flag="waiver")) == 2
    old = lambda day: G.confidence(option(), dataclasses.replace(NEED, order_date=day), ULSD)
    assert any("20 days old" in x for x in old(date(2026, 12, 20))["reasons"])
    assert [old(day)["level"] for day in (date(2026, 12, 20), date(2027, 2, 1), date(2027, 5, 10))] == ["high", "medium", "low"]              # a price from November says little about May


def rows_of(options: list[G.Option]) -> list[dict]:
    return [{"id": o.id, "source": o.id, "route": "Tanker to New York Harbor", "landed": {"value": o.landed()}} for o in sorted(options, key=lambda o: o.landed())]


def test_volume_is_filled_from_the_cheapest_up_and_the_last_source_is_marginal():
    a, b, c = option(100, spare=100, id_="a", shared="x"), option(101, spare=150, id_="b", shared="y"), option(110, spare=500, id_="c", shared="z")
    s = G._supply(rows_of([c, a, b]), {o.id: o for o in (a, b, c)}, NEED)               # 300 thousand barrels
    assert [(x["option"], x["volume_kb"]) for x in s["steps"]] == [("a", 100), ("b", 150), ("c", 50)]
    assert s["marginal_option"] == "c" and s["marginal_cost"]["value"] == pytest.approx(c.landed()) and s["short_kb"] == 0
    assert s["average_cost"]["value"] == pytest.approx((100 * a.landed() + 150 * b.landed() + 50 * c.landed()) / 300)


def test_two_options_on_one_corridor_share_its_room():
    a, b = option(100, spare=200, id_="a", shared="same"), option(101, spare=200, id_="b", shared="same")
    s = G._supply(rows_of([a, b]), {"a": a, "b": b}, NEED)
    assert [x["option"] for x in s["steps"]] == ["a"] and s["covered_kb"] == 200 and s["short_kb"] == 100 and "cover 200 of 300" in s["text"]


def test_the_supply_curve_goes_on_past_the_need():
    """100, then 150 more, then a source whose volume nobody knows. The dear ship shares the room of the cheap one, so it adds nothing."""
    a, b, c, d = option(100, spare=100, id_="a", shared="x"), option(101, spare=100, id_="b", shared="x"), option(110, spare=150, id_="c", shared="z"), option(120, spare=None, id_="d", shared="w")
    s = G._supply(rows_of([a, b, c, d]), {o.id: o for o in (a, b, c, d)}, dataclasses.replace(NEED, volume_kb=50.0))
    assert [x["option"] for x in s["steps"]] == ["a"]
    assert [(x["option"], x["from_kb"], x["volume_kb"]) for x in s["stack"]] == [("a", 0, 100), ("c", 100, 150), ("d", 250, None)]


def test_a_volume_that_nobody_can_check_is_not_called_enough():
    """EIA reports no movements inside a region, so BARREL cannot say what a line from Los Angeles to Phoenix has room for."""
    a, b = option(100, spare=None, id_="a", shared="x"), option(99, spare=100, id_="b", shared="y")
    alone = G._supply(rows_of([a]), {"a": a}, NEED)
    assert alone["steps"][0]["unchecked"] and "BARREL cannot check how much a can send" in alone["text"] and "can cover all" not in alone["text"]
    both = G._supply(rows_of([a, b]), {"a": a, "b": b}, NEED)
    assert [x["option"] for x in both["steps"]] == ["b", "a"] and both["text"].endswith("That is the marginal barrel. BARREL cannot check how much a can send.")
    assert "can cover all of the volume" in G._supply(rows_of([option(id_="c")]), {"c": option(id_="c")}, NEED)["text"]


def test_no_priced_option_means_no_marginal_barrel():
    s = G._supply([], {}, NEED)
    assert s["marginal_option"] is None and s["covered_kb"] == 0 and s["short_kb"] == 300
    assert s["marginal_cost"]["value"] is None and s["marginal_cost"]["data_class"] is DataClass.UNAVAILABLE


def test_the_example_for_fuel_credits_is_simple_arithmetic():
    """14% of each gallon needs a credit at $1.00: 14 cents a gallon, or $5.88 a barrel."""
    line = L.credits_line()
    assert (line.fixed.low, line.fixed.mid, line.fixed.high) == pytest.approx((0.12 * 0.5 * 42, 5.88, 0.16 * 1.5 * 42))
    assert line.data_class is DataClass.SCENARIO and L.BASIS[line.basis] == "Hypothetical example" and "not a published figure" in line.how and "14 cents a gallon" in line.how
    assert L.weakest([line]) is DataClass.SCENARIO


def test_a_change_in_fuel_credits_moves_only_the_options_that_owe_them():
    free = option()
    owes = dataclasses.replace(free, lines=(*free.lines, L.credits_line()))
    assert owes.landed() == pytest.approx(free.landed() + 5.88)
    assert owes.landed(credits=50) == pytest.approx(owes.landed() + 2.94) and free.landed(credits=50) == pytest.approx(free.landed())


def test_the_example_price_is_the_gulf_price_without_the_credits_it_includes():
    b, gulf = L.book(), G.Price(130.0, pd.Timestamp("2026-12-22"), "ULSD, Gulf Coast", "region", "ULSD", DataClass.REPORTED)
    abroad, home = G.example_price(b, "rotterdam", gulf), G.example_price(b, "tulsa", gulf)
    assert abroad.value == pytest.approx(130 - 5.88) and home.value == pytest.approx(130)
    assert all(p.fit == "example" and p.data_class is DataClass.SCENARIO and p.name.startswith("Hypothetical") for p in (abroad, home))
    jet = dataclasses.replace(gulf, grade="JET")                       # a jet price holds no fuel credits, so there is nothing to take off
    assert G.example_price(b, "rotterdam", jet).value == pytest.approx(130) and G.example_price(b, "rotterdam", None) is None


def test_a_port_on_the_west_coast_starts_from_the_los_angeles_price():
    """No pipeline brings it fuel from the Gulf Coast. A barrel in San Francisco at the Gulf Coast price would win every comparison in Los Angeles."""
    b, gulf = L.book(), G.Price(130.0, pd.Timestamp("2026-12-22"), "ULSD, Gulf Coast", "region", "ULSD", DataClass.REPORTED)
    west = G.Price(160.0, pd.Timestamp("2026-12-22"), "CARB diesel, Los Angeles", "hub", "ULSD_CARB", DataClass.REPORTED)
    example = lambda place, public=lambda place: west: G.example_price(b, place, G.yardstick(b, place, gulf, public))
    for port in ("san_francisco", "seattle"):
        p = example(port)
        assert (p.value, p.grade, p.fit) == (160.0, "ULSD_CARB", "example") and "the Los Angeles price of $160.00" in p.name and "fuel credits" not in p.name
    assert example("tulsa").value == example("atlanta").value == 130 and example("ulsan").value == pytest.approx(130 - 5.88)
    assert example("seattle", lambda place: None).value == 130                         # Los Angeles has no public price for jet fuel


def test_a_tariff_that_was_not_confirmed_says_so():
    """The file marks what a second reader found again. A filed rate without that mark may have been replaced."""
    figure = lambda **more: L._figure({"low": 3.0, "mid": 3.0, "high": 3.0, "method": "Posted rate.", **more})
    old, seen, guess = figure(basis="tariff"), figure(basis="tariff", verified=True), figure(basis="assumption")
    assert not old.confirmed and old.how == f"Posted rate. {L.UNCONFIRMED}" and seen.confirmed and seen.how == guess.how == "Posted rate." and guess.confirmed
    o = option()
    doubted = dataclasses.replace(o, lines=(dataclasses.replace(o.lines[0], confirmed=False), *o.lines[1:]))
    assert G.confidence(o, NEED, ULSD)["reasons"] == ["The transport cost is a filed tariff."] and "could not confirm it" in G.confidence(doubted, NEED, ULSD)["reasons"][0]
    joined = G._merge([o.lines[0], doubted.lines[0]])
    assert not joined.confirmed and G._merge([o.lines[0], o.lines[0]]).confirmed


# ---------------------------------------------------------------------------
# What the user types
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("change, error, words", [
    ({"grade": "AVGAS"}, LookupError, "Unknown grade"), ({"destination": "atlantis"}, LookupError, "Unknown destination"), ({"destination": "rotterdam"}, LookupError, "Unknown destination"),
    ({"volume_kb": 0}, ValueError, "above zero"), ({"volume_kb": 0.4}, ValueError, "at least 1"), ({"volume_kb": float("nan")}, ValueError, "above zero"), ({"window_days": 400}, ValueError, "1 to 365 days"),
    ({"needed_by": date(2026, 11, 1)}, ValueError, "before the order date"), ({"needed_by": date(2028, 1, 1)}, ValueError, "within a year"), ({"modes": ("teleport",)}, ValueError, "Choose transport"),
    ({"prices": (G.OwnPrice("nowhere", 90.0),)}, LookupError, "Unknown origin"), ({"prices": (G.OwnPrice("rotterdam", 0.0),)}, ValueError, "wrong unit"),
    ({"prices": (G.OwnPrice("rotterdam", 3.10),)}, ValueError, "wrong unit"),                       # dollars a gallon, entered as dollars a barrel
    ({"prices": (G.OwnPrice("rotterdam", 9_000.0),)}, ValueError, "wrong unit"), ({"edits": (G.LineEdit("x", "origin", 1.0),)}, ValueError, "cannot change"),
    ({"edits": (G.LineEdit("x", "transport", -1.0),)}, ValueError, "not a possible value"), ({"edits": (G.LineEdit("x", "transport", float("inf")),)}, ValueError, "not a possible value"),
    ({"waits": (("marine", 999.0),)}, ValueError, "0 to 180 days"),
])
def test_impossible_requests_are_refused_in_plain_words(change, error, words):
    with pytest.raises(error, match=words):
        G.check_need(L.book(), dataclasses.replace(NEED, **change))


def test_a_quality_or_other_adjustment_may_be_negative():
    G.check_need(L.book(), dataclasses.replace(NEED, edits=(G.LineEdit("x", "quality", -1.5), G.LineEdit("x", "other", -0.5))))


def test_grades_without_a_rule_are_not_checked_and_say_so(make_repo):
    empty = make_repo({("M", "stocks", "ULSD", "US"): pd.Series([1.0], index=[pd.Timestamp("2025-01-31")])})
    for grade, product in (("ULSD", "DISTILLATE"), ("JET", "JET")):
        answer = specification.check(empty, grade, product, "new_york_harbor", date(2026, 7, 1), None)
        assert answer["status"] == "not_checked" and answer["text"].startswith("Not checked")


def test_the_gasoline_rules_are_asked_once_they_exist(monkeypatch):
    asked = []

    def rules(repo, **question) -> dict:
        asked.append(question)
        if question["place"] == "Boston, MA":
            raise LookupError("No rule covers this place.")
        return {"status": "failed", "text": "RBOB is needed there in summer.", "rule": "Reformulated gasoline", "sources": [{"id": "S", "publisher": "EPA", "title": "Rule", "url": "u", "date": None, "quote": "long"}]}

    check = lambda place: specification.check(None, "CBOB", "GASOLINE", place, date(2027, 7, 1), 8.8)
    monkeypatch.setattr(specification, "_rules", lambda: None)
    assert check("new_york_harbor")["status"] == "not_checked" and "not available" in check("new_york_harbor")["text"]
    monkeypatch.setattr(specification, "_rules", lambda: rules)
    assert check("new_york_harbor") == {"status": "failed", "text": "RBOB is needed there in summer.", "rule": "Reformulated gasoline", "date": None,
                                        "sources": [{"id": "S", "publisher": "EPA", "title": "Rule", "url": "u", "date": None}]}
    assert asked[0] == {"grade": "CBOB", "place": "New York Harbor", "lat": pytest.approx(40.7), "lon": pytest.approx(-74.0167), "on": date(2027, 7, 1), "rvp_psi": 8.8}
    assert check("boston") == {"status": "not_checked", "text": "Not checked. No rule covers this place.", "rule": None, "date": None, "sources": []}


def test_rbob_for_california_is_checked_as_the_states_own_recipe(monkeypatch):
    """California may sell no other RBOB. Asked about plain RBOB, the rules refuse every gasoline grade there all year."""
    asked = []
    monkeypatch.setattr(specification, "_rules", lambda: lambda repo, **q: asked.append(q["grade"]) or {"status": "passed", "text": "Fine.", "rule": "A rule", "date": "2027-10-31"})
    found = [specification.check(None, grade, "GASOLINE", place, date(2027, 7, 1)) for grade, place in (("RBOB", "los_angeles"), ("RBOB", "new_york_harbor"), ("CBOB", "san_francisco"))]
    assert asked == ["CARBOB", "RBOB", "CBOB"]
    assert "CARBOB" in found[0]["text"] and found[1]["text"] == found[2]["text"] == "Fine."
    assert all(a["date"] is None for a in found)            # the rules give the last day of a limit, and beside the name of a rule it reads as the first


@pytest.mark.parametrize("grade, on, rvp, status, words", [
    ("RBOB", date(2027, 7, 1), 13.5, "failed", "has 13.5 psi"),                       # a winter-grade cargo
    ("GASOLINE_CONV", date(2027, 7, 1), 13.5, "failed", "above 7.4 psi may not enter"),
    ("RBOB", date(2027, 7, 1), 7.2, "passed", "has 7.2 psi"),
    ("RBOB", date(2027, 7, 1), None, "passed", "certified at 7.4 psi or less"),
    ("RBOB", date(2027, 1, 20), None, "not_checked", "Give the vapor pressure"),
])
def test_a_winter_grade_cannot_go_to_new_york_in_july(make_repo, grade, on, rvp, status, words):
    """The real rules, on the real reference files. A grade that fails keeps the option out of the ranking and names its rule."""
    empty = make_repo({("M", "stocks", "GASOLINE", "US"): pd.Series([1.0], index=[pd.Timestamp("2025-01-31")])})
    spec = specification.check(empty, grade, "GASOLINE", "new_york_harbor", on, rvp)
    assert spec["status"] == status and words in spec["text"] and spec["rule"]
    assert spec["sources"] and all(s["url"].startswith("http") and s["publisher"] and s["title"] for s in spec["sources"])
    if status == "failed":
        assert G.problems(option(), G.timing(option(), NEED, None), spec, None) == [spec["text"]]


def test_the_gasoline_rules_load_in_the_background(monkeypatch):
    asked, done = [], threading.Event()
    monkeypatch.setattr(specification, "_rules", lambda: lambda repo, **q: asked.append(threading.current_thread()) or done.set() or {"status": "passed", "text": "Fine."})
    specification.prepare(None)
    assert done.wait(10) and asked[0] is not threading.current_thread()


def test_the_specification_is_the_first_reason_and_a_name_keeps_its_capital():
    """Every option for a place has the same specification problem, so it says more than the volume or the date of one trip."""
    late = dataclasses.replace(NEED, needed_by=date(2026, 12, 5))
    found = G.problems(option(spare=0.0), G.timing(option(), late, None), {"status": "failed", "text": "California takes only its own recipe."}, None)
    assert len(found) == 3 and G._why({"problems": found}).startswith("California takes") and G._why({"problems": found[1:]}).startswith("it arrives after")
    assert [G._why({"problems": [text]}).split(" ")[0] for text in ("CBOB is too light.", "This area takes RBOB.", "The limit is 9.0 psi.", "7.8 psi is too high.")] == ["CBOB", "this", "the", "7.8"]


RFG = "Reformulated gasoline: areas that chose to join"


@pytest.mark.parametrize("grade, place, fit, rule, elsewhere", [
    ("GASOLINE_CONV", "new_york_harbor", "hub", RFG, True), ("CBOB", "new_york_harbor", "hub", RFG, True), ("GASOLINE_CONV", "houston", "region", RFG, True),
    ("RBOB", "new_york_harbor", "hub", RFG, False),                                                         # RBOB is for the area itself
    ("GASOLINE_CONV", "boston", "region", RFG, False),                                                      # the price there is the harbor's
    ("GASOLINE_CONV", "new_york_harbor", "hub", "State pressure classes outside summer", False)])           # too much vapor pressure is too much anywhere
def test_a_hub_trades_gasoline_that_the_area_around_it_does_not_take(grade, place, fit, rule, elsewhere):
    price = G.Price(96.0, pd.Timestamp("2026-12-22"), "Conventional gasoline", fit, "GASOLINE_CONV", DataClass.REPORTED)
    ask = lambda local, status: G.sold_elsewhere(L.book(), dataclasses.replace(NEED, destination=place, grade=grade), G.GRADES[grade], local, {"status": status, "text": "", "rule": rule})
    assert ask(price, "failed") is elsewhere and not ask(price, "passed") and not ask(None, "failed")


# ---------------------------------------------------------------------------
# The real dataset
# ---------------------------------------------------------------------------
def answer(repo, **change) -> dict:
    """An answer as the screen receives it. NaN would fail here."""
    return json.loads(json.dumps(G.run(repo, G.Need(**change)), default=str, allow_nan=False))


def everything(a: dict) -> list[dict]:
    return a["options"] + a["needs_price"]


@pytest.fixture(scope="module")
def harbor(repo) -> dict:
    return answer(repo)


@pytest.mark.data
def test_every_total_adds_up(harbor):
    assert harbor["options"] and harbor["needs_price"]
    for o in everything(harbor):
        known = [x["value"] for x in o["lines"] if x["value"] is not None]
        costs = [x["value"] for x in o["lines"][1:] if x["value"] is not None]
        assert o["lines"][0]["id"] == "origin" and o["trip"]["value"] == pytest.approx(sum(costs))
        assert sum(x["value"] for x in o["parts"]) == pytest.approx(sum(known))
        assert o["trip_low"] <= o["trip"]["value"] <= o["trip_high"]
        if o["landed"]["value"] is not None:
            assert o["landed"]["value"] == pytest.approx(o["origin_price"]["value"] + sum(costs)) and o["landed_cents"] == pytest.approx(o["landed"]["value"] / 42 * 100)
        assert {x["part"] for x in o["lines"]} <= set(G.PARTS)
        assert len(o["path"]) >= 2 and all(-90 <= p["lat"] <= 90 and -180 <= p["lon"] <= 180 for p in o["path"])


@pytest.mark.data
def test_only_options_with_a_price_that_can_do_the_job_are_ranked(harbor):
    ranked = [o for o in harbor["options"] if o["rank"]]
    assert [o["rank"] for o in ranked] == list(range(1, len(ranked) + 1)) and ranked == harbor["options"][:len(ranked)]
    assert [o["landed"]["value"] for o in ranked] == sorted(o["landed"]["value"] for o in ranked)
    assert all(not o["problems"] for o in ranked) and all(o["problems"] and o["rank"] is None for o in harbor["options"][len(ranked):])
    for o in harbor["needs_price"]:
        assert o["rank"] is None and o["landed"]["value"] is None and o["origin_price"]["value"] is None and o["origin_price"]["data_class"] == "UNAVAILABLE"
        assert o["lines"][0]["value"] is None and "No public price" in o["lines"][0]["how"]
        assert "beats the best option only if" in o["what_changes"]


@pytest.mark.data
def test_the_origin_price_is_the_published_one(repo, harbor):
    price = P.price(repo, "ULSD_USGC", "$/bbl")
    gulf = next(o for o in harbor["options"] if o["source_id"] == "houston")
    assert gulf["origin_price"]["value"] == pytest.approx(price.iloc[-1]) and gulf["origin_price"]["period"] == price.index[-1].strftime("%Y-%m-%d")
    assert gulf["origin_price"]["data_class"] == "REPORTED" and gulf["origin_price"]["ref"].startswith("series:D.price_spot.ULSD.USGC@")
    assert repo.get("D.price_spot.ULSD.USGC").dropna().iloc[-1] * 42 == pytest.approx(gulf["origin_price"]["value"])            # EIA publishes $/gal
    assert gulf["landed"]["data_class"] == "SCENARIO" and harbor["prices_as_of"] == gulf["origin_price"]["period"]


@pytest.mark.data
def test_typing_the_break_even_price_puts_an_option_level_with_the_best(repo, harbor):
    best = harbor["options"][0]["landed"]["value"]
    option = next(o for o in harbor["needs_price"] if not o["problems"])
    typed = answer(repo, prices=(G.OwnPrice(option["source_id"], option["buy_below"]["value"]),))
    same = next(o for o in typed["options"] if o["id"] == option["id"])
    assert same["landed"]["value"] == pytest.approx(best) and same["origin_price"]["data_class"] == "SCENARIO" and same["lines"][0]["basis"] == "Your figure"
    assert [o["what_changes"].startswith("It costs the same as") for o in typed["options"][:3]] == [True, True, False]           # a tie is called a tie
    cheaper = answer(repo, prices=(G.OwnPrice(option["source_id"], option["buy_below"]["value"] - 5),))
    assert cheaper["options"][0]["source_id"] == option["source_id"] and cheaper["options"][0]["rank"] == 1
    assert cheaper["answer"].endswith("That uses your price at the origin.") and "your price" not in harbor["headline"]
    # The price to beat stays in view after the user typed one, and so does the hypothetical one.
    assert cheaper["options"][0]["buy_below"]["value"] == pytest.approx(option["buy_below"]["value"]) and cheaper["options"][0]["buy_below_gulf"]["value"] == pytest.approx(option["buy_below_gulf"]["value"])
    assert cheaper["options"][0]["example"]["price"] == option["example"]["price"] and cheaper["options"][0]["example"]["to_best"]["value"] == pytest.approx(option["example"]["to_best"]["value"])
    assert cheaper["options"][1]["buy_below"] is None                   # a published price is not for the user to beat


@pytest.mark.data
def test_every_change_shows_the_figure_it_replaced(repo, harbor):
    first = harbor["options"][0]
    a = answer(repo, prices=(G.OwnPrice("houston", 130.0),), waits=(("pipeline", 1.0),),
               edits=(G.LineEdit(first["id"], "transport", 9.0), G.LineEdit(first["id"], "other", 0.25), G.LineEdit(first["id"], "transit_days", 3.0), G.LineEdit(first["id"], "available_kb", 50.0)))
    changed = next(o for o in a["options"] if o["id"] == first["id"])
    usual = {x["id"]: x["usual"] for x in changed["lines"] if x["usual"] is not None}
    assert usual == pytest.approx({"origin": first["origin_price"]["value"], "transport": next(x["value"] for x in first["lines"] if x["id"] == "transport")})      # nothing stood in the line for other costs
    assert (changed["timing"]["usual_lead_days"], changed["timing"]["usual_travel_days"]) == (first["timing"]["lead_days"], first["timing"]["travel_days"])
    assert changed["volume"]["usual"] == pytest.approx(first["volume"]["spare"]["value"])
    assert all(x["usual"] is None for x in first["lines"]) and first["timing"]["usual_travel_days"] is None and first["volume"]["usual"] is None


@pytest.mark.data
def test_an_edited_cost_changes_the_total_by_that_much(repo, harbor):
    first = harbor["options"][0]
    line = next(x for x in first["lines"] if x["id"] == "transport")
    a = answer(repo, edits=(G.LineEdit(first["id"], "transport", line["value"] + 1.0), G.LineEdit(first["id"], "other", 0.25)))
    changed = next(o for o in a["options"] if o["id"] == first["id"])
    assert changed["landed"]["value"] == pytest.approx(first["landed"]["value"] + 1.25)
    edited = {x["id"]: x for x in changed["lines"]}
    assert edited["transport"]["data_class"] == "SCENARIO" and edited["transport"]["basis"] == "Your figure"
    with pytest.raises(LookupError, match="not in this list"):
        G.run(repo, G.Need(edits=(G.LineEdit("made-up", "transport", 1.0),)))


@pytest.mark.data
def test_a_change_waits_while_the_mode_filter_hides_its_trip(repo, harbor):
    """Hiding pipelines must not turn an earlier change to a pipeline into an error, and must leave the ships as they were."""
    pipe = next(o for o in harbor["options"] if o["mode"] == "pipeline")
    a = answer(repo, modes=("marine",), edits=(G.LineEdit(pipe["id"], "transport", 9.0),))
    assert a["modes"] == harbor["modes"] and {x["mode"]: x["trips"] > 0 for x in a["modes"]} == {"pipeline": True, "marine": True, "rail": False, "truck": False}      # the filter counts what it hides
    assert {o["mode"] for o in a["options"]} == {"marine"} and a["options"][0]["id"] == next(o["id"] for o in harbor["options"] if o["mode"] == "marine")


@pytest.mark.data
def test_an_edited_travel_time_moves_the_date_and_the_interest(repo, harbor):
    first = harbor["options"][0]
    a = answer(repo, edits=(G.LineEdit(first["id"], "transit_days", 1.0),))
    changed = next(o for o in a["options"] if o["id"] == first["id"])
    interest = lambda o: next(x["value"] for x in o["lines"] if x["id"] == "interest")
    assert changed["timing"]["arrive"] < first["timing"]["arrive"] and changed["timing"]["travel_days"] == 1
    assert interest(changed) == pytest.approx(interest(first) / first["timing"]["travel_days"])


@pytest.mark.data
def test_a_typed_volume_limits_what_an_option_supplies(repo, harbor):
    first = harbor["options"][0]
    a = answer(repo, edits=(G.LineEdit(first["id"], "available_kb", 120.0),))
    step = a["supply"]["steps"][0]
    assert step["option"] == first["id"] and step["volume_kb"] == pytest.approx(120) and len(a["supply"]["steps"]) == 2
    assert sum(x["volume_kb"] for x in a["supply"]["steps"]) == pytest.approx(300) and a["supply"]["marginal_option"] == a["supply"]["steps"][1]["option"]
    volume = next(o for o in a["options"] if o["id"] == first["id"])["volume"]
    assert volume["status"] == "part" and volume["spare"]["data_class"] == "SCENARIO" and volume["text"].startswith("Your figure: 120")


@pytest.mark.data
def test_volume_comes_from_the_history_of_the_corridor(repo, harbor):
    arc = next(a for a in N.month(repo, "DISTILLATE").arcs if a.id == "P3>P1:pipeline")
    line = next(o for o in harbor["options"] if o["mode"] == "pipeline" and o["source_id"] == "houston")
    assert line["volume"]["now"]["value"] == pytest.approx(arc.moved) and line["volume"]["highest"]["value"] == pytest.approx(arc.high)
    assert line["volume"]["spare"]["value"] == pytest.approx((arc.limit - arc.moved) * harbor["window_days"])
    assert line["volume"]["now"]["ref"] == arc.ref and line["volume"]["now"]["data_class"] == arc.data_class         # one EIA series is the whole corridor, so it opens its lineage
    assert harbor["rate_kbd"] == pytest.approx(harbor["volume_kb"] / harbor["window_days"])


@pytest.mark.data
def test_a_trip_that_lands_too_late_is_shown_but_not_ranked(repo):
    a = answer(repo, needed_by=date.today() + timedelta(days=5))
    late = [o for o in everything(a) if o["timing"]["status"] == "late"]
    assert late and all(o["rank"] is None and any("arrives after" in p for p in o["problems"]) for o in late)


@pytest.mark.data
def test_when_nothing_arrives_in_time_the_answer_names_the_first_to_land(repo):
    a = answer(repo, needed_by=date.today() + timedelta(days=5))
    assert a["options"] and all(o["rank"] is None for o in a["options"]) and a["supply"]["marginal_option"] is None and a["sensitivity"] == []
    first = min(a["options"], key=lambda o: o["timing"]["arrive"])
    assert a["headline"].startswith("No option with a price can do the job") and f"The first to arrive comes from {first['source']}" in a["headline"]
    assert "it cannot do the job: it arrives after" in next(o for o in a["needs_price"] if o["problems"])["what_changes"]


@pytest.mark.data
def test_a_route_that_carried_nothing_shows_no_figure_instead_of_zero(repo):
    """EIA reports no distillate from the East Coast to the West Coast. That is a blank, not a zero."""
    a = answer(repo, destination="los_angeles", needed_by=date.today() + timedelta(days=75))
    never = next(o for o in a["options"] if o["source_id"] == "new_york_harbor")
    assert never["volume"]["now"]["value"] is None and never["volume"]["now"]["data_class"] == "UNAVAILABLE" and never["volume"]["status"] == "none"
    assert "does not support any volume" in never["volume"]["text"] and never["rank"] is None


@pytest.mark.data
def test_the_waiver_is_not_used_after_it_ends(repo):
    end = L.book().waiver_end
    view = repo.view((end - timedelta(days=45)).isoformat())             # a fixed day, because an order cannot come before the last published price
    before, after = (answer(view, order_date=end + timedelta(days=d), needed_by=end + timedelta(days=d + 60)) for d in (-40, 10))
    lapsed = lambda a: [o for o in everything(a) if any("waiver covers" in p for p in o["problems"])]
    assert not lapsed(before) and lapsed(after) and all(o["rank"] is None for o in lapsed(after))


@pytest.mark.data
def test_nobody_plans_with_the_waiver_before_it_was_issued(repo):
    """The first waiver is from 17 March 2026. A view of 2024 used to name a foreign ship as the cheapest way into Florida."""
    foreign = lambda a: [o["id"] for o in everything(a) if o["id"].endswith("-WAIVER")]
    for day in ("2019-03-01", "2024-06-15", "2026-03-16"):
        view = repo.view(day)
        for place in ("port_everglades", "los_angeles", "new_york_harbor"):
            a = answer(view, destination=place)
            assert not foreign(a) and "waiver" not in a["headline"] and a["options"], (day, place)
        assert G.catalogue(view)["waiver_end"] is None
    first = repo.view("2026-03-17")
    assert foreign(answer(first, destination="port_everglades")) and G.catalogue(first)["waiver_end"] == L.book().waiver_end.isoformat()
    answer(repo.view("2024-06-15"), edits=(G.LineEdit("P3-P1-SHIP-HOUSTON-NEWYORK-WAIVER", "transport", 3.0),))         # a change to a hidden trip waits. It is not an error


@pytest.mark.data
def test_a_winner_that_needs_the_waiver_says_so_and_names_the_next_best(repo):
    view = repo.view((L.book().waiver_end - timedelta(days=45)).isoformat())             # a day on which the waiver still holds
    a = answer(view, destination="port_everglades")
    best, second = a["options"][:2]
    assert best["id"].endswith("-WAIVER") and second["id"].endswith("-JA")
    assert "needs approval under the Jones Act waiver, and many requests are refused" in a["headline"]
    assert f"Without it, the cheapest is {second['source']} by" in a["headline"] and f"${second['landed']['value']:,.2f}" in a["headline"]


@pytest.mark.data
def test_an_order_cannot_come_before_the_last_published_price(repo):
    """December's price for a barrel bought in January would be a look into the future."""
    last = P.price(repo, "ULSD_USGC").index[-1].date()
    with pytest.raises(ValueError, match="before the last published prices"):
        G.run(repo, G.Need(order_date=last - timedelta(days=1)))
    assert answer(repo, order_date=last)["order_date"] == last.isoformat()


@pytest.mark.data
def test_a_local_price_for_another_grade_is_not_compared_as_if_it_were_the_same(repo):
    """EIA's Los Angeles price is for CARB diesel, and its New York gasoline price is for conventional gasoline."""
    for place, grade, other in (("los_angeles", "ULSD", "CARB diesel"), ("new_york_harbor", "RBOB", "conventional gasoline"), ("new_york_harbor", "ULSD_CARB", "ULSD")):
        a = answer(repo, destination=place, grade=grade, needed_by=date.today() + timedelta(days=75))
        assert f"price for {other}. That is another grade" in a["headline"] and "costs less today" not in a["headline"] + a["local"]["text"]
        assert a["local"]["buying_here_is_cheaper"] is None and "do not compare directly" in a["local"]["text"]
        assert other in a["options"][0]["versus_local"]["note"]
    same = answer(repo)
    assert "another grade" not in same["headline"] and same["options"][0]["versus_local"]["note"] is None and same["local"]["buying_here_is_cheaper"] is not None


@pytest.mark.data
def test_the_gulf_coast_price_is_the_local_price_in_a_gulf_port(repo):
    """BARREL buys at this price in Houston, so a buyer in Houston can too. The headline once sent him to Los Angeles, $49 dearer, without a word."""
    for grade, price in (("ULSD", "ULSD_USGC"), ("GASOLINE_CONV", "GASOLINE_USGC")):
        a = answer(repo, destination="houston", grade=grade, needed_by=date.today() + timedelta(days=75))
        gulf, best = P.price(repo, price, "$/bbl").iloc[-1], a["options"][0]
        gap = best["landed"]["value"] - gulf
        assert a["local"]["is_here"] and a["local"]["price"]["value"] == pytest.approx(gulf) and a["local"]["best_less_local"]["value"] == pytest.approx(gap) == best["versus_local"]["value"]
        assert f"${abs(gap):,.2f} {'above' if gap > 0 else 'below'} the US Gulf Coast price" in a["headline"] and ("so buying there costs less today" in a["headline"]) == (gap > 0)
    here = {d["id"] for d in G.catalogue(repo)["destinations"] if d["has_price"]}
    assert "houston" in here and not here & {"dallas", "tampa", "port_everglades", "boston", "chicago"}                   # inland Texas has no public price, and Florida only a distant one


@pytest.mark.data
def test_a_lifting_period_longer_than_the_time_to_delivery_is_named(repo, harbor):
    a = answer(repo, window_days=120)
    assert any("You lift over 120 days, but you need the barrels within 30 days. So a part of the volume would land too late." == n for n in a["notes"]) and not any("You lift over" in n for n in harbor["notes"])


@pytest.mark.data
def test_a_price_typed_for_the_destination_is_not_ignored_in_silence(repo, harbor):
    a = answer(repo, prices=(G.OwnPrice("linden", 140.0),))
    assert a["notes"][-1] == "Your price for New York Harbor is not used here, because that is where the barrel goes." and not any("Your price" in n for n in harbor["notes"])


@pytest.mark.data
def test_two_origins_on_one_corridor_do_not_share_a_highest_month(repo):
    """The Gulf Coast got gasoline from Central and from South America. Their highest months differ, so the sum is not a month that happened."""
    m = N.month(repo, "GASOLINE", "2026-09")
    arcs = [a for a in m.arcs if a.kind == "import" and a.destination == "P3" and a.route.origin_region == "LATAM"]
    assert len({a.high_month for a in arcs}) > 1
    room = G._leg_room(m, arcs[0].route, "GASOLINE")
    assert room.high == pytest.approx(sum(a.high for a in arcs)) and room.high_month is None and "add up to" in room.text and "The highest month in five years" not in room.text


@pytest.mark.data
def test_a_price_for_another_grade_is_flagged_and_its_difference_left_open(repo):
    a = answer(repo, destination="los_angeles", grade="ULSD_CARB", needed_by=date.today() + timedelta(days=75))
    best = a["options"][0]
    quality = next(x for x in best["lines"] if x["id"] == "quality")
    assert quality["value"] is None and quality["data_class"] == "UNAVAILABLE" and "CARB diesel" in quality["how"]
    assert "a price for ULSD, because no public price for CARB diesel exists there" in a["headline"]
    assert a["local"]["is_here"] and a["local"]["price"]["ref"].startswith("series:D.price_spot.")


def season(month: int, day: int, days: int) -> dict:
    """An order on the next such day. A fixed date would soon lie before the last published price, and the module refuses such an order."""
    today = date.today()
    start = next(d for d in (date(today.year, month, day), date(today.year + 1, month, day)) if d >= today)
    return {"order_date": start, "needed_by": start + timedelta(days=days)}


SUMMER, WINTER = season(5, 10, 52), season(1, 4, 37)                    # needed on 1 July, and on 10 February


@pytest.mark.data
@pytest.mark.parametrize("grade", ["GASOLINE_CONV", "CBOB"])
def test_the_harbor_ranks_conventional_gasoline_in_summer_and_warns(repo, grade):
    """The city needs reformulated gasoline in summer. The harbor goes on trading the other kind, and EIA goes on pricing it."""
    a = answer(repo, grade=grade, **SUMMER)
    spec = a["options"][0]["specification"]
    assert a["options"][0]["rank"] == 1 and "sell elsewhere" in a["notes"][0] and "choose RBOB" in a["notes"][0]
    assert spec["status"] == "not_checked" and spec["rule"].startswith(G.RESERVED) and "all year" in spec["text"] and "takes reformulated gasoline" in spec["text"]
    assert not any("sell elsewhere" in note for note in answer(repo, grade=grade, **WINTER)["notes"])
    days = P.price(repo, "GASOLINE_NYH").index
    assert all(((days.year == year) & (days.month == m)).sum() >= 15 for year in (2024, 2025, 2026) for m in range(5, 10))


@pytest.mark.data
def test_the_headline_names_the_rule_that_stops_every_option(repo):
    a = answer(repo, destination="los_angeles", grade="CBOB", **SUMMER)
    assert everything(a) and all(o["rank"] is None and o["problems"][0].startswith("California takes only") for o in everything(a))
    assert a["headline"].startswith("CBOB does not meet the gasoline rules around Los Angeles, CA") and "California takes only" in a["headline"]
    assert all("cannot do the job" in o["what_changes"] and "california" not in o["what_changes"] for o in a["options"])


@pytest.mark.data
def test_the_answer_comes_first_and_what_it_leaves_open_after_it(repo, harbor):
    """The screen prints the answer large and the caveats below it. That the volume is not covered counts more than the grade of a price."""
    assert harbor["headline"] == " ".join([harbor["answer"], *harbor["caveats"]]) and harbor["answer"].startswith("The cheapest barrel that reaches New York Harbor by")
    far = answer(repo, destination="los_angeles", grade="ULSD_CARB", volume_kb=90_000, needed_by=date.today() + timedelta(days=75))
    assert far["caveats"][0] == far["supply"]["text"] and "The rest needs an origin" in far["caveats"][0] and far["caveats"][1].startswith("At the origin, BARREL uses a price for ULSD")
    assert far["headline"] == " ".join([far["answer"], *far["caveats"]]) and not any(c in far["answer"] for c in far["caveats"])


@pytest.mark.data
def test_freight_on_the_water_is_no_test_where_only_pipelines_go(repo, harbor):
    a = answer(repo, destination="denver", prices=(G.OwnPrice("el_dorado", example=True),))
    assert {o["mode"] for o in a["options"]} == {"pipeline"} and a["sensitivity"] and not {"ships_down", "ships_up"} & {c["id"] for c in a["sensitivity"]}


def test_a_remark_leaves_out_what_the_dates_count_already():
    """The arrival date holds the wait for a slot. "Add up to five days of waiting" would make a reader count it twice."""
    b = L.book()
    pipe = G._remark(b.routes["P3-P1-PIPE-COLONIAL-HOUSTON-LINDEN"])
    assert pipe.startswith("The main land route to New York Harbor.") and "waiting" not in pipe and pipe.endswith(".")
    assert G._remark(b.routes["P3-P2-BARGE-BATONROUGE-CHICAGO"]) == "" and "miles" not in G._remark(b.routes["P3-P2-BARGE-BATONROUGE-CINCINNATI"])


@pytest.mark.data
def test_a_vapor_pressure_that_breaks_the_rule_is_named(repo):
    """CBOB at 9.0 psi is fine in Tampa. "CBOB does not meet the rules" would be wrong."""
    a, fine = answer(repo, destination="tampa", grade="CBOB", rvp_psi=13.0, **SUMMER), answer(repo, destination="tampa", grade="CBOB", rvp_psi=9.0, **SUMMER)
    assert a["headline"].startswith("CBOB at 13 psi does not meet the gasoline rules around Tampa, FL") and fine["options"][0]["rank"] == 1


@pytest.mark.data
def test_california_gets_a_ranking_for_rbob_and_no_verdict_while_the_grade_is_open(repo):
    """The Gulf Coast price is for conventional gasoline. Until the user adds the difference in grade, cheaper than Los Angeles proves nothing."""
    a = answer(repo, destination="los_angeles", grade="RBOB", **SUMMER)
    best, gap = a["options"][0], a["local"]["best_less_local"]["value"]
    assert best["rank"] == 1 and "CARBOB" in best["specification"]["text"] and "leaves out what the difference in grade is worth" in a["local"]["text"]
    assert a["local"]["buying_here_is_cheaper"] is (True if gap > 0 else None)
    mine = answer(repo, destination="los_angeles", grade="RBOB", edits=(G.LineEdit(best["id"], "quality", 0.0),), **SUMMER)
    assert mine["local"]["buying_here_is_cheaper"] is (gap > 0) and "leaves out" not in mine["local"]["text"]


@pytest.mark.data
def test_a_price_from_another_market_is_never_used_as_the_price_here(repo):
    """Only New York Harbor, the Gulf Coast and Los Angeles have a public price."""
    a = answer(repo, destination="chicago")
    assert a["local"] is None and all(o["versus_local"]["value"] is None for o in everything(a))
    tulsa = [o for o in everything(a) if o["source_id"] == "tulsa"]
    assert tulsa and all(o["origin_price"]["value"] is None for o in tulsa)
    assert {o["source_region"] for o in a["options"]} == {"Gulf Coast"}
    florida = answer(repo, destination="port_everglades", grade="JET")
    assert not florida["local"]["is_here"] and florida["local"]["buying_here_is_cheaper"] is None and all(o["versus_local"]["value"] is None for o in everything(florida))


@pytest.mark.data
def test_a_price_typed_at_a_pipeline_joint_keeps_the_longer_trip(repo):
    """Houston to Minneapolis goes through Tulsa. A price for Tulsa adds an option and must not remove one."""
    before = answer(repo, destination="minneapolis", grade="GASOLINE_CONV")
    after = answer(repo, destination="minneapolis", grade="GASOLINE_CONV", prices=(G.OwnPrice("tulsa", 100.0),))
    through = {o["id"] for o in everything(before) if "+" in o["id"]}
    assert through and {o["id"] for o in everything(before)} == {o["id"] for o in everything(after)}
    joined = next(o for o in before["options"] if "+" in o["id"])
    b, legs = L.book(), joined["id"].split("+")
    assert next(x["value"] for x in joined["lines"] if x["id"] == "transport") == pytest.approx(sum(b.routes[i].cost.span.mid for i in legs))
    assert [p["id"] for p in joined["path"]][1] == b.routes[legs[0]].destination


@pytest.mark.data
def test_a_cost_nobody_publishes_is_named_and_lowers_confidence(repo):
    a = answer(repo, destination="los_angeles", needed_by=date.today() + timedelta(days=75))
    ship = next(o for o in everything(a) if o["source_id"] == "new_york_harbor")
    loading = next(x for x in ship["lines"] if x["id"] == "dock")
    assert loading["value"] is None and loading["data_class"] == "UNAVAILABLE" and ship["confidence"]["level"] != "high"
    assert any("leaves it out" in r for r in ship["confidence"]["reasons"])


@pytest.mark.data
def test_imports_carry_fuel_credits_as_a_labelled_example(repo, harbor):
    for grade, owes in (("ULSD", True), ("GASOLINE_CONV", True), ("HEATING_OIL", False), ("JET", False)):
        a = harbor if grade == "ULSD" else answer(repo, grade=grade)
        for o in everything(a):
            line = next((x for x in o["lines"] if x["id"] == "fuel_credits"), None)
            assert (line is not None) == (owes and o["kind"] == "import"), (grade, o["id"])
            if line:
                assert line["value"] == pytest.approx(5.88) and line["low"] < line["value"] < line["high"]
                assert line["data_class"] == "SCENARIO" and line["basis"] == "Hypothetical example" and line["part"] == "regulatory" and "RIN" in line["how"]
                assert any("fuel credits is a hypothetical example" in r for r in o["confidence"]["reasons"])
    foreign = next(o for o in harbor["needs_price"] if o["kind"] == "import")
    mine = answer(repo, edits=(G.LineEdit(foreign["id"], "fuel_credits", 1.0),))
    changed = next(o for o in mine["needs_price"] if o["id"] == foreign["id"])
    assert changed["trip"]["value"] == pytest.approx(foreign["trip"]["value"] - 4.88) and changed["buy_below"]["value"] > foreign["buy_below"]["value"] + 4.8
    assert next(x for x in changed["lines"] if x["id"] == "fuel_credits")["basis"] == "Your figure"


@pytest.mark.data
def test_an_origin_without_a_price_gets_a_hypothetical_one_beside_the_ranking(harbor):
    gulf = next(o for o in harbor["options"] if o["source_id"] == "houston")["origin_price"]["value"]
    for o in harbor["needs_price"]:
        e = o["example"]
        assert o["rank"] is None and o["landed"]["value"] is None and o["origin_price"]["value"] is None               # the example never fills the real columns
        assert e["price"]["value"] == pytest.approx(gulf - (5.88 if o["kind"] == "import" else 0)) and e["price"]["data_class"] == "SCENARIO" and e["price"]["note"].startswith("Hypothetical")
        assert e["landed"]["value"] == pytest.approx(e["price"]["value"] + o["trip"]["value"], abs=0.2)                 # losses and insurance follow the price, so the trip differs by cents
        assert e["to_best"]["value"] == pytest.approx(e["landed"]["value"] - harbor["options"][0]["landed"]["value"]) and e["landed_low"] <= e["landed"]["value"] <= e["landed_high"]
    assert all(o["example"] is None for o in harbor["options"])


@pytest.mark.data
def test_accepting_the_hypothetical_price_ranks_the_option_and_keeps_its_label(repo, harbor):
    first = next(o for o in harbor["needs_price"] if not o["problems"])
    a = answer(repo, prices=(G.OwnPrice(first["source_id"], example=True),))
    now = next(o for o in a["options"] if o["id"] == first["id"])
    assert now["rank"] and now["landed"]["value"] == pytest.approx(first["example"]["landed"]["value"]) and now["origin_price"]["data_class"] == "SCENARIO"
    assert now["lines"][0]["basis"] == "Hypothetical example" and now["origin_price"]["note"].startswith("Hypothetical") and any("Nobody offered it" in r for r in now["confidence"]["reasons"])
    assert first["id"] not in {o["id"] for o in a["needs_price"]}


@pytest.mark.data
def test_the_sensitivity_names_the_winner_of_each_case(harbor):
    ids = {o["id"] for o in harbor["options"] if o["rank"]}
    base = {c["id"]: c for c in harbor["sensitivity"]}
    assert set(base) == {"low", "high", "ships_down", "ships_up", "slow", "example", "credits_down", "credits_up"}
    guests = {o["id"]: o for o in harbor["needs_price"] if not o["problems"]}
    for c in base.values():
        assert c["changes_winner"] == (c["option"] != harbor["options"][0]["id"])
        assert c["option"] in ({*ids, *guests} if c["id"] in {"example", "credits_down", "credits_up"} else ids) and c["hypothetical"] == (c["option"] in guests)
        assert ("hypothetical" in c["text"]) == c["hypothetical"]
    landed = [harbor["options"][0]["landed"]["value"], *(o["example"]["landed"]["value"] for o in guests.values())]
    assert base["example"]["landed"]["value"] == pytest.approx(min(landed)) and base["credits_down"]["landed"]["value"] <= base["example"]["landed"]["value"] <= base["credits_up"]["landed"]["value"]
    assert base["ships_down"]["landed"]["value"] <= harbor["options"][0]["landed"]["value"] + 1e-9 <= base["ships_up"]["landed"]["value"] + 2e-9


@pytest.mark.data
def test_nothing_is_called_a_quote_and_every_source_can_be_opened(harbor):
    assert "not a quote" in harbor["statement"] and len(harbor["method"]) >= 5 and len(harbor["limitations"]) >= 5
    cited, known = {i for o in everything(harbor) for x in o["lines"] for i in x["source_ids"]}, {s["id"]: s for s in harbor["sources"]}
    assert cited <= set(known) and all(s["url"].startswith("http") for s in known.values() if s["url"])
    assert all(x["how"] for o in everything(harbor) for x in o["lines"])


@pytest.mark.data
def test_the_past_uses_the_prices_of_its_day(repo):
    view = repo.view("2024-06-15")
    a = answer(view)
    assert a["order_date"] == "2024-06-15" and a["prices_as_of"] <= "2024-06-14"
    gulf = next(o for o in a["options"] if o["source_id"] == "houston")
    price = P.price(repo, "ULSD_USGC", "$/bbl")
    assert gulf["origin_price"]["value"] == pytest.approx(price[a["prices_as_of"]]) and any("today's costs with the prices of that day" in n for n in a["notes"])
    assert not any(o["conditions"] for o in everything(a)) and any(o["conditions"] for o in everything(answer(repo)))    # the file's remarks on routes describe today


@pytest.mark.data
@pytest.mark.parametrize("how", ["noise", "missing"])
def test_nothing_published_later_changes_a_past_answer(repo, how):
    """Every figure that came out after the day is changed or taken away. The copy starts with nothing remembered, so an old answer cannot hide a leak."""
    view = repo.view("2024-06-15")
    later = later_repo(repo, view.as_of, how)
    past = later.view("2024-06-15")
    for need in ({}, {"destination": "los_angeles", "grade": "RBOB"}, {"destination": "port_everglades", "grade": "JET"}):
        assert answer(past, **need) == answer(view, **need), need
    assert G.catalogue(past) == G.catalogue(view)
    if how == "noise":
        assert answer(later) != answer(repo)                # the control: seen from today, the same copy gives another answer


@pytest.mark.data
def test_every_destination_and_grade_in_the_list_gives_an_answer(repo):
    c = json.loads(json.dumps(G.catalogue(repo), default=str, allow_nan=False))
    grades = {p["id"]: [g["id"] for g in p["grades"]] for p in c["products"]}
    assert c["defaults"]["destination"] in {d["id"] for d in c["destinations"]} and {"new_york_harbor", "los_angeles"} <= {d["id"] for d in c["destinations"] if d["has_price"]}
    for d in c["destinations"]:
        for product in d["products"]:
            a = G.run(repo, G.Need(destination=d["id"], grade=grades[product][0]))
            assert a["options"] or a["needs_price"], (d["id"], product)
            assert a["headline"].endswith(".") and "None" not in a["headline"]
    priced = {o["id"] for o in c["origins"] if o["prices"]}
    assert "houston" in priced and "rotterdam" not in priced
