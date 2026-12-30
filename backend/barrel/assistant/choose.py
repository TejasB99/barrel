"""Chooses the tool that fits a question.

The rules run in order and the first that fits wins. They look only at what ``reader`` found:
identifiers, numbers and cues. Each rule is one line, so it is easy to see why a question went
where it did.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from . import lexicon as L
from . import links
from .answer import CannotAnswer
from .endpoints import offered
from .reader import Reading
from .tool import Context
from .tools_reference import two_words, word_of
from .tracks import MEASURES

#: Measures that the ranking of stocks covers. No measure at all means stocks.
STOCKS = {None, "stocks", "stock_change"}
#: Lines that bring supply to a region.
SOURCES = {"imports", "receipts", "net_receipts", "production"}
#: Products that the gasoline rules speak about, and the ones that name one type.
GASOLINES = {"GASOLINE", "GASOLINE_FIN", "GASOLINE_BC", "RBOB", "CBOB", "GASOLINE_RFG", "GASOLINE_CONV", "ETHANOL"}
GASOLINE_TYPES = {"RBOB", "CBOB", "GASOLINE_RFG", "GASOLINE_CONV"}
#: The tools for the gasoline rules.
RULE_TOOLS = {"gasoline_rules", "blend_check"}
CANNOT = "I cannot answer that from the data here."


@dataclass(frozen=True)
class Elsewhere:
    """A subject that has its own screen and no tool here."""

    cue: str
    title: str
    screen: str
    router: str
    path: str
    method: str
    closest: tuple[str, ...]

    def refusal(self) -> CannotAnswer:
        if offered(self.router, self.path, self.method):
            reason = f"I cannot show the {self.title} in an answer. The {links.SCREENS[self.screen]} screen has it."
        else:
            reason = f"The {self.title} part of BARREL is not installed here, so I cannot answer that yet."
        return CannotAnswer(reason, self.closest)


ELSEWHERE: dict[str, Elsewhere] = {e.cue: e for e in (
    Elsewhere("saved", "list of saved scenarios", "scenarios", "scenarios", "/scenario/saved", "GET", ("What happens if East Coast receipts fall by 100 kb/d?", "What if a hurricane hits the Gulf Coast?")),
    Elsewhere("watchlist", "watchlist", "overview", "brief", "/watchlist", "GET", ("Which markets experienced the largest changes this week?", "What looks unusual right now?")),
)}


# ---------------------------------------------------------------------------
# Small tests that several rules share
# ---------------------------------------------------------------------------
def _measure(r: Reading) -> str | None:
    return next((m for m in r.measures if m in MEASURES), None)


def _ranks(r: Reading) -> bool:
    """Whether the question sets regions or products side by side."""
    return r.has("which", "all_regions", "all_products") or r.has("rank") and not _about_one(r)


def _about_one(r: Reading) -> bool:
    """A superlative about one market: "the main reason East Coast stocks are low", "the highest US crude production". It picks a reason, a week or a move, never another region."""
    one = (r.product or _measure(r) or r.hubs == ["CUSHING"]) and len(r.regions) + len(r.hubs) == 1 and _lines(r) == 1
    return bool(one and r.has("rank") and not r.asks_rank and not r.has("which", "compare", "all_regions", "all_products", "refinery"))


def _one_market(r: Reading) -> bool:
    return (bool(r.product) and bool(r.regions or r.hubs) or "spr" in r.measures) and not r.has("all_regions", "all_products")


def _states_a_change(r: Reading) -> bool:
    """"East Coast distillate receipts down 100 kb/d": a line, a direction and a size, and no question about the past. The size must not drop out of the answer."""
    sized = any(s.unit in {"kb/d", "%", "points"} and not s.to for s in r.sizes)
    asks = r.asks_if or r.asks_what or r.asks_past or r.periods or r.since or r.back or r.target or r.standing or r.about_prices or r.words > 12
    return bool(sized and r.direction and L.CHANGING & set(r.measures) and not asks
                and not r.has("why", "when", "which", "how_many", "show", "chart", "compare", "rank", "last_time", "ever", "year_ago", "seasonal", "deviation", "now", "last_week", "weekly", "monthly", "share", "replace", "reach", "forecast", "estimate", "accurate", "source", "define"))


def _hypothetical(r: Reading) -> bool:
    """A change that has not happened: "what if", or a size with a length, or a shock with no date in the past."""
    if r.has("whatif") or r.shocks and r.has("would") and not r.names.get("event"):                 # "what would a cold January do to distillate stocks"
        return True
    changes = bool(r.direction or r.shocks or r.units or r.sizes) or r.has("stop", "outage", "delay")
    if r.has("if") and changes or r.has("would") and r.has("outage", "stop") and r.sizes and not r.asks_past:          # "what would a 1 million barrel a day outage do to gasoline"
        return True
    if r.days and r.sizes and (r.direction or r.has("outage", "stop")):
        return True
    if _states_a_change(r):
        return True
    return bool(r.shocks or r.has("outage", "stop") and (r.measures or r.units or r.days)) and not (r.periods or r.has("event", "last_time", "why", "refinery") and not r.shocks)


def _asks_meaning(r: Reading) -> bool:
    """"What does X mean", "what is a crack spread", "what is PADD 1", "which PADD is Texas in"."""
    if word_of(r) is None or _inside(r):
        return False
    if r.has("when", "how_long") and any(t.endswith("_season") for t in r.terms) and not (r.products or r.measures or r.regions):          # "when is driving season"
        return True
    if r.has("define") or r.states and ("padd" in r.terms or r.has("all_regions")) and not (r.products or r.measures):
        return True
    if r.asks_if and r.states and r.regions and not (r.products or r.measures or r.countries or r.about_prices or r.has("spec", "may")) and r.words <= 6:         # "is Ohio in PADD 2"
        return True
    if not r.asks_what:
        return False
    if r.asks_a or not (r.products or r.sizes) and word_of(r).startswith("unit."):                        # "what does a coker do"
        return True
    if r.direction or r.standing or r.has("steo", "run_out"):            # "what is the build in crude" asks for a figure
        return False
    ideas = {"tight", "regime", "similar", "deviation", "spec"} | ({"complex"} if "complexity" in r.terms else set())         # cues that also name an idea
    if r.about_prices or r.periods or r.sizes or r.cues - ideas - {"seasonal", "steo"} or r.has("spec") and r.words > 5:
        return False
    named = [bool(r.measures), bool(r.products), bool(r.regions or r.hubs), bool((r.terms or r.has(*ideas) or r.target) and not r.measures)]
    return sum(named) == 1


def _happened(r: Reading) -> bool:
    """Something in the library of events: one by name, one kind of event, or storms and outages in the past."""
    if r.has("whatif", "if") or r.has("would") and not (r.names.get("event") or r.asks_past) or r.has("forecast") and not r.names.get("event_kind"):
        return False
    if _colonial_stopped(r) and r.asks_past and not (r.products or r.measures or r.about_prices):          # "how long was the Colonial pipeline down in 2021"
        return True
    if r.names.get("event_kind") and not (r.measures or r.products or r.about_prices or r.direction or r.terms and _asks_meaning(r)):               # "refineries in turnaround"
        return True
    past = r.periods or r.since or r.back or r.has("which", "how_many", "event") or r.asks_past and r.has("rank")
    return bool(r.names.get("event") or r.has("event") or r.names.get("event_kind") and (past or r.has("show", "now") or r.asks_what or r.asks_if) or (r.shocks or r.has("outage") and r.has("refinery")) and past and not r.has("why"))


def _asks_effect(r: Reading) -> bool:
    """What one event did to the market, or how long it took to pass. "The effect of a storm like Harvey" has not happened, so it is a scenario."""
    if r.has("if", "again") or r.has("whatif") and not r.has("effect") or r.has("would") and not (r.names.get("event") or r.asks_past):
        return False
    if r.has("autopsy") or r.asks_past and _colonial_stopped(r) and r.has("effect", "recover"):
        return True
    if not r.names.get("event"):
        return bool(r.shocks or r.names.get("event_kind")) and not r.has("forecast") and (r.has("recover") or r.has("effect") and bool(r.periods))
    if r.has("effect", "recover", "foresee", "alert", "order", "elsewhere", "eve") or r.has("how_long") and r.has("seasonal", "restore"):
        return True
    return bool(r.has("why") and r.measures or r.about_prices and not r.has("why", "last_time", "when"))


def _colonial_stopped(r: Reading) -> bool:
    """The pipeline has stopped three times in the library of events, so the question may mean any of them."""
    return r.has("colonial") and (r.has("outage", "stop") or r.direction == "down") and not r.days


def _months_ahead(r: Reading) -> bool:
    """A month, a season or a year ahead, more than 12 weeks ahead, EIA's own outlook, or a balance for the months to come."""
    if "utilization" in r.measures:                         # only the weekly forecast has it
        return False
    if r.has("forecast") and r.has("ever", "run_out") and _measure(r) in STOCKS:         # "will stocks hit a record low"
        return True
    if r.has("steo") or r.has("balance") and (r.has("forecast") or r.ahead_weeks):
        return True
    return (r.ahead_weeks or 0) > 12 or r.has("forecast") and r.period is not None and r.period.kind != "day"


def _looks_ahead(r: Reading) -> bool:
    """A question about a time that has not come, such as "will stocks be tight in March"."""
    return bool(r.has("forecast") and (r.period or r.ahead_weeks or r.has("next_month", "next_week")))


def _turns(r: Reading) -> bool:
    """"When will East Coast distillate stocks bottom?", "when do gasoline stocks peak this winter?"."""
    return bool(r.has("turning") and not r.has("usually") and (r.has("forecast") or r.has("when") and not r.asks_past) and _measure(r) in STOCKS and not (r.about_prices or r.has("whatif", "if")))


def _about_that_event(r: Reading) -> bool:
    """After an answer about one event: "how long did it take to recover?", "what did it do to prices?"."""
    return r.has("effect", "recover", "foresee", "order", "elsewhere") and not (r.has("whatif", "if", "again", "reach", "forecast") or r.names.get("event") or r.shocks or r.sizes or r.goal)


def _moves_on_record(r: Reading) -> bool:
    """"The largest stock moves since 2010", "top 5 distillate draws on the East Coast". The changes of this week belong to another tool."""
    long = r.back and (r.back[1] == "year" or r.back[1] == "month" and r.back[0] >= 6)
    ever = r.has("ever") or _about_one(r) and not r.has("now", "last_week", "previous_week", "previous_month", "last_month", "forecast", "estimate")          # "the biggest draw in Cushing"
    return bool(r.has("rank") and (r.has("change") or r.direction) and (r.since or long or r.periods or ever) and (r.about_prices or _measure(r) in STOCKS) and not r.has("why", "compare", "same_week"))


def _by_the_week(r: Reading) -> bool:
    """"The biggest weekly draw in US distillate since 2020", "when did stocks last draw 5 million barrels in a week". The record of unusual moves counts four weeks, so it does not answer these."""
    asks = r.has("rank") or r.has("last_time") and any(s.unit == "MMbbl" for s in r.sizes)
    return bool(r.has("weekly") and (r.direction or r.has("change")) and asks and _measure(r) in STOCKS and not (r.about_prices or r.has("why", "whatif", "if", "forecast", "all_regions", "now", "last_week", "previous_week")))


def _one_price(r: Reading) -> bool:
    """One price at one place, such as New York Harbor ULSD. A spread or a crack is made of two."""
    spot = [m for m in r.markets if m in {"WTI", "BRENT", "HEATING_OIL_NYH", "PROPANE_MB"}]
    return r.about_prices and not r.has("spread", "crack", "arb", "fair") and (len(spot) == len(r.markets) == 1 or not r.markets and len(r.products) == 1 and len(r.regions) + len(r.hubs) == 1)


def _past_estimate(r: Reading) -> bool:
    """"What was your estimate for last week?" A day or a week in the past picks one earlier report."""
    dated = r.period is not None and r.period.kind in {"day", "week"} or r.has("last_week", "previous_week")
    return dated and (r.has("nowcast") or r.has("estimate") and _measure(r) in STOCKS | {"utilization", "runs"})


def _names_refinery(r: Reading) -> bool:
    """A refinery by name. A town on its own, such as Houston, means its region."""
    if not r.names.get("refinery"):
        return False
    return r.has("refinery", "owner", "complex", "refining_margin", "which_crude") or "capacity" in r.measures or bool(r.units) or not r.regions and not r.products or not r.regions and bool(r.names.get("crude_grade") or set(r.measures) & {"production", "yield", "runs", "utilization"})


def _plant(r: Reading) -> bool:
    """One refinery by name, or a kind of refinery."""
    return _names_refinery(r) or bool(r.names.get("plant_type"))


def _asks_margin(r: Reading) -> bool:
    """What a refinery earns on a barrel. A crack spread needs no plant, and has a price of its own."""
    if r.has("whatif", "if") and r.has("outage", "stop"):
        return False
    crude = r.has("which_crude") or r.names.get("crude_grade")
    if r.has("crude_used"):
        return False
    return bool(r.has("refining_margin") or crude and _plant(r) and r.has("price") or r.has("crack") and not r.terms and (_plant(r) or r.has("refinery") or crude) or r.has("which_crude") and (_plant(r) or r.has("refinery")) and not set(r.measures) - {"runs"})


def _asks_output(r: Reading) -> bool:
    """What a refinery makes under other conditions, or what a kind of refinery makes: "what does Baytown make from heavy crude", "what does a coking refinery make"."""
    makes = {"production", "yield"} & set(r.measures) or r.has("per_barrel")
    if "stocks" in r.measures or r.about_prices:
        return False
    if r.has("crude_used"):                                             # "what crude does Baytown run"
        return _plant(r) or r.has("refinery")
    new_rate = any(s.to and s.unit == "%" for s in r.sizes)
    if _plant(r):
        return bool(r.names.get("crude_grade") and not r.has("which") or makes and (r.units or r.names.get("plant_type") or new_rate) or r.names.get("plant_type") and not r.has("rank", "which", "how_many", "accurate") and not r.regions or r.names.get("refinery") and new_rate)
    without = r.units and not r.has("which", "rank", "how_many", "show", "whatif", "if")                    # "what would Gulf Coast refineries make without the cokers"
    return bool(r.has("per_barrel") and (makes or r.has("refinery")) and not r.countries or makes and r.has("refinery") and (new_rate or without))


def _asks_list(r: Reading) -> bool:
    """Several refineries: by company, by place, by unit, or the ones that a public report calls shut."""
    if r.has("down_now") or r.has("refiners") and r.has("rank", "which") and not (r.names.get("refinery") or r.has("refining_margin", "whatif", "if", "crude_used") or r.about_prices):
        return True
    if (r.has("refinery") or r.names.get("crude_grade") and "runs" in r.measures) and r.has("which", "rank") and not r.has("all_regions", "crude_used", "whatif", "if", "why") and ({"production", "runs"} & set(r.measures) or r.names.get("crude_grade")) and not _names_refinery(r):       # "which refinery makes the most diesel"
        return True
    named = r.names.get("company")
    pair = len(r.names.get("refinery", [])) == 2 and r.has("compare", "rank")                              # "is Garyville bigger than Baytown"
    return bool(named and (r.has("refinery", "owner", "rank", "which", "how_many") or {"capacity", "runs"} & set(r.measures) or r.units) or pair)


def _asks_basins(r: Reading) -> bool:
    """"How much crude does the Permian produce", "crude production by basin". EIA's weekly report does not split output that way."""
    makes = _measure(r) in {"production", "field_production"} or r.has("by_basin") or not r.measures and r.has("share", "comes_from")          # "what share of US crude comes from the Permian"
    return bool(makes and (r.names.get("basin") or r.has("by_basin")) and not (r.about_prices or r.countries or r.names.get("refinery") or r.names.get("company") or r.has("whatif", "if", "refinery", "refining_margin", "which_crude")))


def _asks_flows(r: Reading) -> bool:
    """Which movements between regions are large, or far from normal: "largest flows between regions", "which corridors run above normal"."""
    moves = r.has("flow", "between_regions") or {"receipts", "shipments", "net_receipts"} & set(r.measures) and r.has("between_regions")
    return bool(moves and not r.regions and not r.countries and not r.has("why", "if", "whatif", "colonial", "route", "depend") and (r.has("rank", "which", "show", "change", "seasonal", "deviation", "between_regions") or r.standing or r.direction))


#: What BARREL has for the United States only. Of other countries it has their trade with the United States, and nothing else.
_AT_HOME = {"stocks", "stock_change", "days_supply", "production", "field_production", "demand", "runs", "utilization", "capacity", "yield"}
#: Words for a movement between the United States and another country.
_TRADED = ("flow", "partner", "supplier", "goes_where", "buyer", "comes_from", "arrives", "share", "depend", "cargo", "net_trade")


def _abroad(r: Reading) -> bool:
    return bool(r.countries or r.has("abroad")) and not (r.regions or r.hubs or r.states or r.names.get("refinery") or r.has("whatif", "if", "event"))


def _asks_abroad(r: Reading) -> bool:
    """"European diesel stocks", "how much crude does Saudi Arabia produce". A US figure would be the answer to another question."""
    moves = {"imports", "exports", "receipts", "shipments"} & set(r.measures) or r.has(*_TRADED)
    at_home = _AT_HOME & set(r.measures) or r.has("tight", "alert", "regime", "seasonal", "refinery") or r.asks_have and not r.measures          # "how much diesel does Germany have"
    return bool(_abroad(r) and at_home and not moves)


def _asks_price_abroad(r: Reading) -> bool:
    """"The gasoil crack in Europe", "the price of jet in Asia"."""
    return _abroad(r) and r.about_prices and not (r.markets or r.has("arb", "break_even"))


def _asks_crude_price(r: Reading) -> bool:
    """"The basis for Bakken crude". Only WTI at Cushing and Brent have a price."""
    return bool(r.about_prices and r.names.get("crude_grade") and not r.markets and not (_plant(r) or r.has("refinery", "which_crude", "refining_margin", "crack", "whatif", "if")))


def _asks_arbitrage(r: Reading) -> bool:
    """Whether a price gap pays for the trip."""
    fuel = not r.products or set(r.products) - {"CRUDE"}
    return bool(fuel and not r.markets and not r.has("whatif", "if", "fair", "why") and not _asks_meaning(r) and (r.has("arb") or r.has("break_even") and (r.products or len(r.regions) + len(r.hubs) > 1)))


def _asks_conversion(r: Reading) -> bool:
    """"Convert 100 kb/d for 14 days to barrels", "how many gallons are in 5 million barrels"."""
    nothing = not (r.regions or r.products or r.countries or r.hubs or r.names.get("refinery") or r.about_prices)
    return bool(r.has("convert") and nothing)


def _on_report_day(r: Reading) -> bool:
    """"Expected draw in distillate tomorrow." The next weekly report is what comes out then."""
    due = r.has("report_day", "from_eia") or r.has("this_week") and r.has("forecast")                       # "will distillate draw this week"
    named = r.products or r.implied_product or r.hubs or r.has("forecast") and not r.unknown                 # "what do you expect from EIA" is about the whole report. "What will the traffic be tomorrow" is not
    return bool(due and (r.has("forecast") or r.direction or r.asks_what) and named and not (r.about_prices or r.ahead_weeks or r.periods or r.has("if", "whatif", "when", "why", "accurate", "rank")) and _measure(r) in STOCKS | {"utilization", "runs"})


def _price_change(r: Reading) -> bool:
    """"What if WTI rises $10 a barrel": a scenario changes barrels, and BARREL has no model of what a price does to them."""
    barrels = r.shocks or r.units or L.CHANGING & set(r.measures) or r.has("outage", "stop", "refinery", "flow", "delay") or any(s.unit in {"kb/d", "MMbbl"} for s in r.sizes)
    return bool(r.has("whatif", "if") and r.about_prices and not barrels and not r.names.get("event") and (r.direction or r.sizes))


def _asks_weather(r: Reading) -> bool:
    """"Is there a storm in the Gulf now", "how likely is a hurricane this year". What a storm would do is another question."""
    if r.shocks and (r.has("chance") or r.asks_if and r.has("forecast")) and not (r.products or r.measures or r.sizes or r.direction or r.about_prices or r.has("if", "whatif", "effect", "hurt", "stop", "outage")):
        return True
    return bool("hurricane" in r.shocks and r.has("now") and (r.asks_if or r.has("which", "show", "alert")) and not (r.has("if", "whatif", "effect") or r.measures or r.sizes or r.direction))


def _asks_coverage(r: Reading) -> bool:
    """What EIA publishes and what is missing. A question about one figure belongs to that figure."""
    return r.has("coverage") and not (r.about_prices or r.has("checks", "revised", "why", "whatif", "if", "forecast"))


def _asks_route(r: Reading) -> bool:
    """How to bring a product to one place. Between two whole regions, the movements by pipeline and by water say more."""
    somewhere = r.hubs or r.states or r.names.get("port") or r.destination and not _inside(r)
    return bool(r.has("route") and r.product and somewhere and not (r.measures or r.countries or r.about_prices or r.has("why")))


def _inside(r: Reading) -> bool:
    """A movement between two US regions."""
    return bool(r.origin and r.destination) and r.origin[0] == r.destination[0] == "region" and r.origin != r.destination


def _lines(r: Reading) -> int:
    """How many lines of data the question names."""
    return max(1, len(r.products)) * max(1, len(r.regions)) * max(1, len([m for m in r.measures if m in MEASURES]))


def _against_past(r: Reading) -> bool:
    return r.has("seasonal", "deviation", "year_ago") or r.target is not None


def _two_ends(r: Reading) -> bool:
    """"Does the Gulf Coast ship more gasoline to the East Coast than to the Midwest?", "more from Europe or from Canada?": two movements side by side."""
    return bool(r.rivals and not (r.about_prices or r.has("whatif", "if", "why", "marginal", "route", "cheapest", "can_ship", "reach", "replace", "depend", "rank")) and _measure(r) in {None, "shipments", "receipts", "net_receipts", "imports", "exports"})


def _asks_transit(r: Reading) -> bool:
    """How long a trip takes."""
    return bool(r.has("how_long") and r.product and (r.destination or r.hubs) and (r.has("route", "marginal", "flow", "goes_where", "arrives", "can_ship", "trip_time") or r.names.get("mode")) and not (r.goal or r.has("stop", "outage", "recover", "whatif", "if")))


def _lasts(r: Reading) -> bool:
    """"How long could the East Coast last without imports?" A cut that starts and does not end."""
    return bool(r.has("how_long") and not (r.days or r.names.get("event") or r.asks_past or r.has("recover")) and (r.has("stop", "outage") or r.sizes and r.direction) and (r.measures or r.origin or r.countries or r.units or r.has("colonial", "refinery")))


# -- gasoline rules -----------------------------------------------------------
def about_gasoline(r: Reading, before: str | None = None) -> bool:
    """Whether to read the question a second time, with the towns, types and seasons that only the gasoline rules use. ``before`` is the tool of the answer before."""
    if _asks_meaning(r) or r.products and not GASOLINES & set(r.products):
        return False
    needs = r.has("restore", "must", "deliver") and GASOLINE_TYPES & set(r.products)
    return bool(r.has("spec", "may", "can_ship") or needs or before in RULE_TOOLS and r.words <= 8)


#: Cues of a question that has a tool of its own, whatever gasoline it names.
_OWN_TOOL = ("tight", "alert", "similar", "regime", "depend", "replace", "marginal", "network", "autopsy", "accurate", "price", "crack", "arb", "fair")


def _strength(r: Reading) -> bool:
    """A pressure or a share of ethanol."""
    return any(s.unit == "psi" for s in r.sizes) or r.ethanol is not None


def _only_rules(r: Reading) -> bool:
    """Nothing in the question belongs to the balance, to prices or to another fuel. "Premium" is a grade here, and a price gap only when nothing else names a rule."""
    gap = r.has("spread") and not (_strength(r) or r.has("may", "can_ship"))
    return not (r.products and not GASOLINES & set(r.products) or set(r.measures) - {"retail"} or r.markets or r.price_only or gap or r.has(*_OWN_TOOL) or _asks_meaning(r))


def _asks_delivery(r: Reading) -> bool:
    """"Can I deliver 9 psi CBOB to Houston?", "where can I sell RFG?", "is E15 legal in Iowa?"."""
    if not _only_rules(r) or r.has("what_fits"):
        return False
    strength = _strength(r)
    kind = GASOLINE_TYPES & set(r.products) or r.names.get("blend")
    if r.has("when") and not strength or r.has("can_ship") and r.origin and r.destination and not strength:
        return False
    if r.has("may", "can_ship") or r.asks_may and (r.has("deliver") or strength):
        return bool(r.products or kind or strength or r.has("spec", "can_ship"))
    return bool(kind and any(s.unit == "psi" for s in r.sizes)) and not r.has("which", "restore", "must", "if", "whatif")      # "9 psi CBOB to Houston, 15 June"


def _asks_rules(r: Reading) -> bool:
    """"What is the RVP limit in Houston?", "when does summer gasoline start?", "which areas need RFG?"."""
    if not _only_rules(r) or r.has("whatif", "if", "effect"):
        return False
    return bool(r.has("spec") or r.has("restore", "must") and GASOLINE_TYPES & set(r.products) or r.names.get("turn") and r.has("when"))


# ---------------------------------------------------------------------------
# The rules
# ---------------------------------------------------------------------------
Rule = tuple[str, Callable[[Reading], object]]
RULES: tuple[Rule, ...] = (
    ("!harm", lambda r: r.has("harm")),                                                                          # nothing after this line sees a question about harming a site
    ("help", lambda r: r.has("help") and not (r.product or r.regions or r.measures)),
    ("convert", _asks_conversion),                                                                              # "convert 100 kb/d for 14 days to barrels"
    ("accuracy", lambda r: r.has("process_model") and not r.has("whatif", "if") and not _asks_meaning(r)),      # "how good is the refinery model"
    ("blend_check", _asks_delivery),                                                                            # "can I deliver 9 psi CBOB to Houston on 15 June"
    ("gasoline_rules", _asks_rules),                                                                            # "what is the RVP limit in Houston", "when does summer gasoline start"
    ("!other_specs", lambda r: r.has("spec", "may") and r.products and not GASOLINES & set(r.products) and not (r.measures or r.about_prices or r.has("similar", "whatif", "refinery"))),
    ("run_scenario", lambda r: "cold" in r.shocks and any(s.unit == "degrees" for s in r.sizes) and not (r.asks_past or r.names.get("event"))),          # "what does a 10 degree colder January do to demand"
    ("refineries", lambda r: r.names.get("crude_grade") and r.has("rank") and r.has("owner", "which", "refinery") and not (r.sizes or r.measures or r.about_prices or _plant(r))),          # "who runs the most heavy crude"
    ("autopsy", _asks_effect),                                                                                  # "what was the effect of Harvey", "how long did it take to recover from the 2021 freeze"
    ("refinery_margin", _asks_margin),                                                                          # "what is the refining margin on the Gulf Coast", "which crude pays best at Baytown"
    ("basins", _asks_basins),
    ("refinery_run", _asks_output),                                                                             # "what does Baytown make from heavy crude", "what does a coking refinery make"
    ("run_scenario", lambda r: _names_refinery(r) and (r.has("whatif", "if") or r.days and r.has("outage", "stop"))),          # "what if the Baytown refinery closes"
    ("run_scenario", lambda r: r.names.get("company") and r.has("whatif", "if") and (r.units or r.has("refinery", "outage", "stop"))),          # "what if Motiva loses its hydrocracker"
    ("refineries", _asks_list),                                                                                 # "which refineries does Valero own", "which refineries are down now"
    ("refinery", _names_refinery),                                                                              # "who owns the Whiting refinery", "is Baytown running"
    ("define", lambda r: two_words(r) is not None or bool(r.terms) and _asks_meaning(r)),                                                   # "what is contango" has a meaning, although BARREL has no curve
    ("!not_covered", lambda r: r.not_covered and not (r.not_covered == ["pipelines"] and r.product)),          # "which pipeline carries diesel to New York" asks for a way to bring it there
    ("!company", lambda r: r.names.get("company") and not (r.products or r.regions or r.measures or r.shocks or r.has("refinery"))),
    ("!weather", _asks_weather),                                                                                   # "is there a storm in the Gulf now"
    ("arbitrage", _asks_arbitrage),                                                                             # "is the arb from the Gulf Coast to New York open for ULSD"
    ("movements", _asks_flows),                                                                                 # "largest flows between regions"
    ("!world", _asks_abroad),                                                                                   # "what are European diesel stocks"
    ("!world_price", _asks_price_abroad),                                                                       # "what is the price of jet in Asia"
    ("!crude_price", _asks_crude_price),                                                                        # "what is the basis for Bakken crude"
    ("accuracy", lambda r: r.has("ledger")),                                                                    # "has the forecast record been changed"
    ("data_checks", lambda r: r.has("weekly_monthly") or r.has("accurate") and r.has("weekly") and not r.has("forecast", "nowcast", "next_out", "estimate", "model")),       # "why does the weekly number differ from the monthly one"
    ("data_sources", lambda r: r.has("sources") and not (r.products or r.regions or r.about_prices)),           # "what sources do you use"
    ("compare_scenarios", lambda r: r.has("compare") and len(r.parts) > 1),                                      # "compare a hurricane with a cold snap"
    ("!price_scenario", _price_change),
    ("!worst_case", lambda r: r.has("worst_case") or r.has("hurt") and r.has("which") and (r.has("outage", "refinery") or r.shocks)),
    ("next_report", _on_report_day),
    ("next_barrel", lambda r: r.has("marginal") or r.has("cheapest") and r.product and "retail" not in r.measures and bool(r.regions or r.hubs) and not r.has("all_regions", "network")),
    ("next_barrel", lambda r: r.has("can_ship") and r.product and r.destination and not (r.measures or r.countries or r.about_prices)),      # "can I ship jet to Boston by 10 January"
    ("next_barrel", _asks_route),                                                                               # "how should I route ULSD to New York Harbor", "ship or pipeline for jet to Boston"
    ("least_cost", lambda r: r.has("network")),
    ("!price_forecast", lambda r: r.about_prices and r.has("forecast", "tomorrow") and not r.has("whatif", "if", "fair")),
    ("events", _happened),
    ("history", _by_the_week),                                                                                  # "the biggest weekly draw in US distillate"
    ("price", lambda r: _moves_on_record(r) and _one_price(r)),                                                  # "the largest moves of New York ULSD since 2020"
    ("past_moves", _moves_on_record),
    ("next_report", _past_estimate),                                                                            # "what was your estimate for the week ending 4 December"
    ("accuracy", lambda r: r.has("accurate") and r.has("forecast", "nowcast", "next_out", "estimate", "model")),        # "how accurate are your forecasts"
    ("next_report", lambda r: r.product and not r.about_prices and _measure(r) in STOCKS | {"utilization", "runs"} and not (r.ahead_weeks or r.periods or r.has("whatif", "if", "accurate"))
     and (r.has("chance") and r.direction and not (r.goal and "stocks" in r.measures) or r.has("estimate") and r.has("change", "why") or r.has("forecast") and r.has("why") and not r.asks_past)),       # "chance of a crude build", "what moved the distillate estimate"
    ("data_checks", lambda r: r.has("checks", "revised")),
    ("!saved", lambda r: r.has("saved")),
    ("!watchlist", lambda r: r.has("watchlist")),
    ("next_barrel", _asks_transit),                                                                             # "how long does it take to ship diesel from Houston to New York"
    ("corridor", lambda r: r.has("pipeline_tariff", "trip_time") and not r.has("whatif", "if", "arb", "how_long")),               # "Colonial tariff to Linden"
    ("run_scenario", _lasts),                                                                                   # "how long could the East Coast last without imports"
    ("reverse", lambda r: r.has("reach")),
    ("replacement", lambda r: r.has("replace")),
    ("run_scenario", _hypothetical),
    ("run_scenario", lambda r: r.has("this_scenario")),
    ("forward_balance", _turns),                                                                                # "when will stocks bottom"
    ("forward_balance", lambda r: r.has("nowcast") and r.period is not None and r.period.kind == "month" and "utilization" not in r.measures),      # "what do you estimate for November"
    ("next_report", lambda r: r.has("nowcast") or r.has("next_out") and not r.has("when") and (r.has("forecast") or r.direction or r.measures)),
    ("releases", lambda r: r.has("release", "fresh", "next_out")),
    ("!price_only", lambda r: r.price_only and r.measures),
    ("define", lambda r: r.terms and r.has("show") and not (r.products or r.regions or r.measures or r.about_prices)),        # "list the PADDs"
    ("define", _asks_meaning),
    ("coverage", _asks_coverage),                                                                               # "what data is missing for jet fuel in the Rocky Mountains"
    ("define", lambda r: r.has("source") and not r.measures and (r.terms or r.has("tight", "regime", "similar", "crack", "deviation"))),    # "how is the tightness score calculated"
    ("source", lambda r: r.has("figure_source") or r.about_prices and r.has("comes_from") or r.has("source") and not r.has("rank", "partner", "depend", "buyer")),
    ("similar_periods", lambda r: r.has("similar") and not r.has("balance", "steo")),                             # "what does the forward balance look like" asks for the balance
    ("regime", lambda r: r.has("regime")),
    ("tightness", lambda r: r.has("tight") and not _looks_ahead(r)),                                             # nobody forecasts the score. "Will stocks be tight in March" asks for the stocks
    ("alerts", lambda r: r.has("alert") and not (_one_market(r) and r.standing)),
    ("brief", lambda r: r.has("brief") and not r.names_a_line),
    ("!pipeline_capacity", lambda r: (r.has("line_capacity") or "capacity" in r.measures and r.names.get("mode") == ["pipeline"] and not r.has("refinery")) and not (r.has("colonial", "whatif", "if") or _inside(r))),          # "what is the capacity of the Explorer pipeline"
    ("corridor", lambda r: r.has("full") and (r.has("colonial") or r.names.get("mode") == ["pipeline"])),          # "how full is Colonial"
    ("corridor", lambda r: r.has("both_ways") and len(r.regions) == 2 and not (r.about_prices or r.has("whatif", "if"))),          # "which way does gasoline flow between the Midwest and the Gulf Coast"
    ("corridor", _two_ends),                                                                                    # "more to the East Coast than to the Midwest"
    ("compare", lambda r: r.side),                                                                              # "which region has lower stocks than the East Coast", "which regions have less than 20 days"
    ("corridor", lambda r: r.has("depend") and len(r.regions) == 2 and not _ranks(r)),                            # "how exposed is the Midwest to the Gulf Coast"
    ("dependency", lambda r: r.has("depend")),
    ("dependency", lambda r: r.has("share") and _measure(r) in SOURCES and r.regions and not r.countries and not _hypothetical(r) and not {"production", "exports"} <= set(r.measures)),      # "what share of East Coast gasoline is imported"
    ("refineries", lambda r: (r.has("refinery") or r.units) and (_ranks(r) or r.has("how_many", "show") or r.states or r.regions and not r.products and not r.has("why")) and _measure(r) in {None, "capacity"}),
    ("refineries", lambda r: r.states and "capacity" in r.measures),
    ("corridor", lambda r: r.countries and (r.origin or r.destination or {"imports", "exports"} & set(r.measures) or r.has("flow") or r.regions and r.products and not (r.measures or r.about_prices))),
    ("corridor", lambda r: _inside(r) and not r.about_prices and not r.has("why")),                              # "how much East Coast gasoline comes from the Gulf Coast"
    ("dependency", lambda r: (r.has("supplier") or r.has("source") and _about_one(r) or r.has("comes_from") and r.product and not r.measures) and r.region not in {None, "US"} and "imports" not in r.measures),          # "the main source of Midwest gasoline"
    ("trade", lambda r: r.has("buyer") and _measure(r) in {None, "imports", "exports"} and not r.has("why")),
    ("destinations", lambda r: r.has("goes_where") and r.region not in {None, "US"} and _measure(r) in {None, "shipments"}),
    ("trade", lambda r: (r.has("partner", "supplier") or r.has("source") and _about_one(r) and _measure(r) == "imports") and not r.has("why") and _measure(r) in {None, "imports", "exports"}),
    ("corridor", lambda r: r.origin and r.destination and not r.about_prices),
    ("corridor", lambda r: (r.has("flow") and r.regions or r.has("colonial")) and _measure(r) in {None, "shipments", "receipts", "net_receipts"}),
    ("fair_value", lambda r: r.has("fair") and not (r.asks_if and r.standing and (r.markets or r.products) and not r.has("spread") and len(r.regions) + len(r.hubs) < 2)),       # "is WTI cheap" asks about one price
    ("price_moves", lambda r: r.has("price") and _ranks(r) and (r.has("change") or r.direction) and not r.markets),
    ("price", lambda r: r.about_prices and "retail" not in r.measures),
    ("forecast", lambda r: r.has("chance") and r.product and r.goal and _measure(r) in STOCKS),                   # "chance of East Coast distillate stocks below 20 million barrels"
    ("history", lambda r: r.has("ever") and not r.has("forecast") and (_measure(r) or r.products or r.hubs)),
    ("explain_stocks", lambda r: r.has("why") and _measure(r) in STOCKS and not _ranks(r)),
    ("look_up", lambda r: r.has("why") and _measure(r) not in STOCKS),
    ("deviations", lambda r: r.has("seasonal", "deviation") and (_ranks(r) or r.has("show", "how_many")) and not _one_market(r)),
    ("deviations", lambda r: r.standing and (_ranks(r) or r.has("how_many")) and not r.has("rank") and _measure(r) in STOCKS and not _one_market(r)),
    ("changes", lambda r: (r.has("change") or r.direction) and (_ranks(r) or r.has("now", "last_week")) and not _one_market(r) and not (r.asks_if and r.products and not _ranks(r)) and not r.has("run_out")),
    ("usual_pattern", lambda r: r.has("same_week") or r.has("turning", "seasonal") and r.has("usually") and _measure(r) in STOCKS and r.products),          # "when do distillate stocks usually peak"
    ("forward_balance", _months_ahead),                                                                         # "where will stocks be in June"
    ("forecast", lambda r: r.has("forecast") or r.ahead_weeks),
    ("history", lambda r: r.has("last_time") and (_measure(r) or r.products or r.hubs or not r.has("refinery"))),
    ("balance", lambda r: r.has("balance")),
    ("look_up", lambda r: r.has("compare") and _lines(r) == 1 and _against_past(r) and not _ranks(r)),           # "compare with the five-year average", "SPR level versus last year"
    ("history", lambda r: r.has("compare") and _lines(r) == 1 and r.periods and not _ranks(r)),                   # "compare now with December 2022", "jet demand vs 2019"
    ("compare", lambda r: r.has("compare") or _lines(r) > 1),
    ("compare", lambda r: _ranks(r) and (_measure(r) or r.products)),
    ("history", lambda r: _about_one(r) and r.extreme and _measure(r) and not (r.direction or r.has("change", "seasonal", "deviation"))),        # "the highest US crude production"
    ("history", lambda r: r.has("chart") or r.since or r.back or len(r.periods) > 1 or r.period and r.period.kind in {"quarter", "year"}),
    ("look_up", lambda r: _measure(r) or r.products and (r.regions or r.hubs) or r.has("overview")),
    ("look_up", lambda r: (r.products or r.regions or r.hubs) and not r.unknown),
)


#: Tools about one market. They fill a gap from the screen or ask for it, so they must not take a question about something else.
_ONE_MARKET = {"look_up", "history", "compare", "balance", "explain_stocks", "usual_pattern", "forecast", "forward_balance"}


def _about_something_else(r: Reading, after: bool) -> bool:
    """"Tell me a story about a dog" has words that BARREL does not know, and it names no market. "It" points at one only after another answer."""
    return bool(r.unknown) and not (r.names_a_line or r.hubs or r.states or r.countries or r.has("here") or after and r.has("it"))


def choose(r: Reading, before: str | None = None) -> str | None:
    """The id of the tool, or None when no rule fits. A subject outside BARREL raises ``CannotAnswer`` with the reason.

    ``before`` is the tool of the answer that the question follows, if there is one.
    """
    if before in {"events", "autopsy"} and _about_that_event(r):
        return "autopsy"
    if before in {"forecast", "next_report", "accuracy", "refinery", "refinery_run", "refinery_margin"} and r.has("accurate") and r.has("it"):
        return "accuracy"
    if before in RULE_TOOLS and _only_rules(r) and (r.names.get("turn") or r.names.get("ask")) and not r.has("whatif", "if"):          # "when does it end?"
        return "gasoline_rules"
    for id, fits in RULES:
        if not fits(r):
            continue
        if id in _ONE_MARKET and _about_something_else(r, before is not None):
            return None
        if not id.startswith("!"):
            return id
        subject = id[1:]
        if subject == "not_covered":
            subject = r.not_covered[0]
        if subject in ELSEWHERE:
            raise ELSEWHERE[subject].refusal()
        _, reason, closest = L.NOT_COVERED[subject]
        raise CannotAnswer(reason, [f"What are US {_word(r.product)} stocks?", closest] if subject == "world" and r.product else [closest])
    return None


#: Tools a short follow-up, such as "and for gasoline?", can reuse with one part changed.
FOLLOWS = {"explain_stocks", "deviations", "changes", "usual_pattern", "dependency", "trade", "corridor", "destinations", "look_up", "history", "compare", "balance", "run_scenario", "replacement", "tightness", "alerts", "regime",
           "similar_periods", "price", "forecast", "refineries", "refinery", "refinery_run", "refinery_margin", "arbitrage", "movements", "coverage", "source", "reverse", "next_report", "events", "autopsy", "past_moves", "next_barrel", "least_cost", "forward_balance", "accuracy", *RULE_TOOLS}
#: Cues that do not ask for anything on their own.
_NEUTRAL = {"also", "here", "it", "now", "present", "this_week", "would", "month_end", "weekly", "monthly", "last_week", "show", "which", "this_scenario", "all_regions", "all_products", "previous_week", "previous_month", "last_month", "year_ago"}
#: The same, after an answer about gasoline rules.
_NEUTRAL_THERE = {"spec", "may", "can_ship", "deliver", "must", "restore"}


#: Tools whose answer belongs to a time, so "and a year ago?" asks them again.
_DATED = {"explain_stocks", "deviations", "changes", "usual_pattern", "dependency", "trade", "corridor", "look_up", "compare", "balance", "tightness", "regime", "movements", "similar_periods", "price"}
_SCENARIOS = {"run_scenario", "replacement"}


def asks_of_scenario(r: Reading) -> str | None:
    """"How long until stocks are back?" and "which region is hit hardest?" after a scenario ask about its result."""
    if r.products or r.regions or r.sizes or r.days or r.shocks or r.countries or r.periods or r.names.get("event"):
        return None
    if r.has("how_long", "when") and r.has("reach", "recover", "restore"):
        return "recovery"
    return "worst" if r.has("hurt") and (r.has("which", "all_regions", "all_products") or r.asks_what) else None


def no_prices_in_scenarios(r: Reading, c: Context) -> None:
    """"What about prices?" after a scenario."""
    if c.previous_tool in {*_SCENARIOS, "compare_scenarios"} and r.about_prices and not (r.products or r.regions or r.hubs or r.markets or r.price_only) and r.words <= 7:
        raise CannotAnswer("BARREL's scenarios move barrels, not prices. No free data shows what a shortage of a given size does to prices. What past shortages did to them is on record.", ["What happened to prices during Hurricane Harvey?", "What is the New York Harbor ULSD price?"])


def follows_on(r: Reading, c: Context) -> bool:
    """Does the question only change a part of the one before it?"""
    if c.previous_tool not in FOLLOWS or not c.previous:
        return False
    if c.previous_tool in _SCENARIOS:
        if asks_of_scenario(r):
            return True
        if r.measures and not (r.sizes or r.days or r.direction or r.has("stop", "if", "whatif", "also")):          # "who else could supply it?" changes nothing in the scenario
            return False
    named = bool(r.names.get("price_unit") and c.previous_tool == "price" or r.names.get("line") and c.previous.get("by") or r.product or r.regions or r.hubs or r.states or r.countries or r.markets or r.price_only or r.periods or r.sizes or r.days or r.ahead_weeks or r.measures or r.units
                 or c.previous_tool == "look_up" and r.has("year_ago", "previous_week", "previous_month") or c.previous_tool in {"look_up", "price"} and r.asks_if and r.standing          # "is that low?"
                 or c.previous_tool in _DATED and r.ago or c.previous_tool == "price" and r.has("it") and r.has("change")          # "and a year ago?", "how much has it moved this week?"
                 or c.previous_tool == "arbitrage" and (r.has("break_even") or r.has("it") and r.has("accurate")))          # "what freight would kill it?", "how often is it open?"
    neutral = _NEUTRAL | ({"marginal", "break_even", "accurate"} if c.previous_tool == "arbitrage" else {"if", "whatif"} if c.previous_tool in _SCENARIOS else {"change"} if c.previous_tool == "price" else set())          # "with freight of 5 cents a gallon", "and if it lasts two weeks?"
    if c.previous_tool in RULE_TOOLS:
        if not _only_rules(r):                              # "and distillate stocks?" is about another subject
            return False
        named, neutral = named or bool(r.ethanol is not None or any(r.names.get(k) for k in ("city", "blend", "season", "level", "octane"))), _NEUTRAL | _NEUTRAL_THERE
    if not named or r.cues - neutral or r.terms or r.not_covered or r.shocks:
        return False
    if not r.has("also") and r.product and (r.regions or r.hubs) and _measure(r):           # "Gulf Coast gasoline stocks" is a question of its own
        return False
    return r.has("also") or not (r.asks_what and not r.has("break_even")) and not r.unknown and r.words <= (8 if r.has("it") else 5)


#: The weekly and the monthly forecast have different names for the same line. The weekly one has no receipts.
_RENAMED = {"forward_balance": {"product_supplied": "demand", "refinery_inputs": "runs"}, "forecast": {"demand": "product_supplied", "runs": "refinery_inputs", "net_receipts": None}}


def follower(r: Reading, c: Context) -> tuple[str, Context]:
    """The tool for a short follow-up, and the inputs it can borrow. "And in June?" after a weekly forecast needs the monthly one, and "in four weeks?" the other way round."""
    before, id = c.previous_tool or "", c.previous_tool or ""
    if before == "refinery" and (r.names.get("crude_grade") or r.units or any(s.unit == "%" for s in r.sizes)):          # "and from heavy crude?"
        return "refinery_run", c
    if before == "replacement" and asks_of_scenario(r):
        return "run_scenario", c
    if before in RULE_TOOLS:                                # the place, the date and the level mean the same in both
        return ("blend_check" if _asks_delivery(r) else before), c
    if before == "forecast" and ((r.ahead_weeks or 0) > 12 or r.period and r.period.kind != "day"):
        id = "forward_balance"
    elif before == "forward_balance" and (r.ahead_weeks and r.ahead_weeks <= 12 or r.period and r.period.kind == "day"):
        id = "forecast"
    if id == before:
        return id, c
    names, line = _RENAMED[id], c.previous.get("measure")
    kept = {k: v for k, v in c.previous.items() if k != "measure"}
    return id, replace(c, previous=kept | ({"measure": names.get(line, line)} if names.get(line, line) else {}))


def closest(r: Reading) -> list[str]:
    """Questions BARREL can answer that are near the one it cannot."""
    from .answer import market_text
    from .registry import EXAMPLES

    product, region = r.product, r.region
    if product and region:
        market = market_text(product, region)
        return [f"What are {market} stocks?", f"Why are {market} stocks changing?", f"How tight is {market}?" if product in {"GASOLINE", "DISTILLATE", "JET", "CRUDE"} else "What can you do?"]
    if product:
        return [f"What are US {_word(product)} stocks?", f"Compare {_word(product)} stocks across all regions."]
    if region:
        return [f"What are {market_text('DISTILLATE', region)} stocks?", f"What are {market_text('GASOLINE', region)} stocks?"]
    return ["What can you do?", EXAMPLES[0], EXAMPLES[6]]


def _word(product: str) -> str:
    from .answer import product_text

    return product_text(product)
