"""What the products of a plant are worth, what its feed costs, and what is left.

    gross product worth = every product times its price
    gross margin        = gross product worth - crude - transport of crude - other feeds
    contribution margin = gross margin - renewable fuel credits - costs that rise and fall with throughput
    cash margin         = contribution margin - costs that stay when the plant slows down

Volumes come from ``process``. Prices come from the price board (``analytics.pricing``), which holds EIA's daily spot
prices. EIA publishes no price for some products and places. A stated proxy then stands in, marked as an estimate, and
the user can replace it. Every price is a weighted sum of board prices plus a constant, so the same rule also prices the
past.

Two costs are inputs of their own. EIA's crude cost includes the way to the refinery, so BARREL takes a typical tariff out
of it and shows it on its own line. The cost that companies report includes bought energy, so BARREL takes the energy of
2025 out of it and puts the energy of today in.

Refiners hand in renewable fuel credits (RINs) for the gasoline and diesel that they make. The spot prices hold that cost,
so a margin without it looks far too good: in 2026 it was more than all other running costs together. A stand-in price that
rests on gasoline or diesel holds it too. No other product needs credits, so BARREL takes the cost out of those prices.

Money is in dollars per barrel of crude, and in thousand dollars a day for the whole plant. Thousand barrels a day times
dollars a barrel gives thousand dollars a day.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import Mapping

import numpy as np
import pandas as pd

from ..analytics import outlook_prices as O
from ..analytics import pricing
from ..core.units import GALLONS_PER_BARREL
from ..scenario import logistics
from ..store.repo import Repo
from . import calibration, inputs, process
from .cache import remembered
from .process import FEEDS, PRODUCTS, Plant, Result, Settings, total_feed

CRUDE = "CRUDE"
FEED = "feed."                      # prefix of the price of a bought feed
MONTH = 21                          # trading days
BOARD = tuple(pricing.PRICES)
COST_MONTHS = 12                    # months behind the usual gap between a region's crude cost and WTI
COST_DELAY = 3                      # months from a day to the last crude cost that EIA has published by then
OWES_CREDITS = ("GASOLINE", "DISTILLATE")       # a refiner owes renewable fuel credits for these two. Jet fuel owes none
#: Published prices that hold the cost of these credits. Heating oil and jet fuel hold none.
HOLD_CREDITS = frozenset({*(i for i, p in pricing.PRICES.items() if p.product in ("GASOLINE", "ULSD")), "US.GASOLINE", "US.ULSD"})

METHOD = (
    "Gross product worth adds up each product's volume times its price.",
    "Gross margin takes away crude and other bought feeds. Contribution margin also takes away renewable fuel credits and the costs that move with throughput. Cash margin takes away all cash operating cost.",
    "Product prices are EIA's daily spot prices at the trading hub of the region. Where EIA has no price, BARREL uses a stand-in, states its rule and marks it as an estimate.",
    "Crude and its transport together cost WTI plus the average gap between WTI and what refiners in the region paid, over the last 12 months that EIA has published.",
    "EIA's crude cost includes transport. BARREL shows a typical tariff into the region on its own line and takes it out of the crude line, so the usual total stays the same.",
    "Operating cost comes from company reports for 2025. BARREL replaces the natural gas and power of 2025 in it with today's prices.",
    "Most operating cost does not fall when a plant slows down, so lost barrels raise the cost of the barrels that are left. Bought energy is the first cost to fall.",
    "Heavy crude costs less than light crude. BARREL takes the gap from EIA's import prices for each gravity. An average crude is a mix, so each of its parts counts with its own gravity. All refineries of a PADD together pay what EIA reports for it.",
    "Renewable fuel credits (RINs) cost what Valero worked out for its latest quarter, for each barrel of gasoline and diesel. PBF Energy publishes almost the same figure. The prices of gasoline and diesel hold this cost. No other product needs credits, so BARREL takes the cost out of every stand-in price that rests on gasoline or diesel.",
)
#: The lines about prices for the public edition.
PUBLIC_METHOD = {
    2: "This public edition has no spot prices. Product prices are EIA's averages for the whole country in this month, from its Short-Term Energy Outlook. Until the month is over, they are EIA's forecast. You can type your own price for every product.",
    3: "Crude and its transport together cost EIA's average for all US refiners in this month, plus the average gap between them and the refiners in the region, over the last 12 months that EIA has published.",
}


def method(repo: Repo) -> list[str]:
    lines = METHOD if usual_credit(repo) else METHOD[:-1]           # the last line is about the cost of credits, which a view of the past may not know
    return [PUBLIC_METHOD.get(i, text) if repo.edition == "public" else text for i, text in enumerate(lines)]


NO_CREDIT = "Renewable fuel credits (RINs). Refiners must hand them in for gasoline and diesel, and BARREL has no figure for this date. The real margin is lower by their cost."
LEFT_OUT = (
    "Freight from the refinery to the buyer. Products are priced at the trading hub, not at the refinery gate.",
    "Grades. Premium gasoline, reformulated gasoline and low-sulfur marine fuel have their own prices.",
    "Gains and losses on stocks, hedges, taxes, interest and investment.",
    "Hydrogen has no price of its own here. The natural gas to make it is part of the bought energy.",
    "The extra gas that a plant buys when a unit stops and makes no fuel gas of its own. Energy for each barrel stays the same in an outage.",
)


def left_out(repo: Repo) -> list[str]:
    return [*([] if usual_credit(repo) else [NO_CREDIT]), *LEFT_OUT]


def money(x: float) -> str:
    """Dollars with the sign in front: "-$1.78"."""
    return f"{'-' if x <= -0.005 else ''}${abs(x):,.2f}"


# ---------------------------------------------------------------------------
# Price rules
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    """How to find one price in $/bbl: a weighted sum of board prices plus a constant."""

    legs: tuple[tuple[str, float], ...]     # price id on the board, weight
    formula: str
    reason: str | None = None               # why a proxy stands in. None if EIA publishes this price for this place
    plus: float = 0.0
    low: float = 1.0                        # range of a proxy, as a share of its value
    high: float = 1.0
    credit: float = 0.0                     # cost of renewable fuel credits that BARREL takes out of the price

    @property
    def proxy(self) -> bool:
        return self.reason is not None

    @property
    def held(self) -> float:
        """How much of the cost of renewable fuel credits the prices behind this one hold, as a share of the cost for a barrel of gasoline."""
        return sum(w for i, w in self.legs if i in HOLD_CREDITS)


def _one(price_id: str, reason: str | None = None) -> Rule:
    return Rule(((price_id, 1.0),), pricing.PRICES[price_id].name, reason)


def _part(price_id: str, share: float, low: float, high: float, reason: str) -> Rule:
    return Rule(((price_id, share),), f"{100 * share:.0f}% of {pricing.PRICES[price_id].short}" if share != 1 else pricing.PRICES[price_id].short, reason, low=low / share, high=high / share)


_NO_INLAND = "EIA publishes no free spot price for this region. The Gulf Coast price stands in."
#: For a stand-in that rests on gasoline or diesel. ``rules_for`` takes the cost out, or this sentence if the view does not know the cost.
_NEEDS_NONE = " The prices of gasoline and diesel hold the cost of renewable fuel credits (RINs). This product needs none, so BARREL takes that cost out."
_RESID = _part("BRENT", 0.90, 0.72, 1.14, "EIA publishes no free fuel oil price now. From 2012 to 2021, US refiners sold residual fuel oil at 90% of the Brent price on average. Yearly averages ran from 72% to 114%.")
_NAPHTHA = _part("GASOLINE_USGC", 0.90, 0.80, 1.05, "BARREL's assumption. EIA has only a yearly naphtha price, for buyers. It was 89% to 109% of Gulf Coast gasoline from 2012 to 2024. A refinery gets less than the buyer pays." + _NEEDS_NONE)
_GASOIL = Rule((("WTI", 0.5), ("GASOLINE_USGC", 0.25), ("ULSD_USGC", 0.25)), "Midway between WTI and the average of Gulf Coast gasoline and diesel",
               "BARREL's assumption. No free price exists. Gasoil for crackers is worth more than crude and less than the products made from it." + _NEEDS_NONE, low=0.85, high=1.15)
_BUTANE = _part("PROPANE_MB", 1.20, 1.00, 1.60, "BARREL's assumption. No free price exists. Butanes hold about 13% more heat per gallon than propane, and they can go into gasoline.")
_COMMON: dict[str, Rule] = {
    "RESID": _RESID,
    "LPG": replace(_one("PROPANE_MB", "The price of propane stands for the whole group. Propylene and butanes usually cost more, so this is on the low side."), high=1.5),
    "PETCHEM_NAPHTHA": _NAPHTHA,
    "ASPHALT": _part("BRENT", 1.00, 0.70, 1.40, "BARREL's assumption. EIA has only a yearly price for buyers, delivered, and it stops in 2024. It was about 120% to 190% of Brent since 2015. A refinery gets less than that."),
    "COKE": Rule((), "Fixed at $16 a barrel", "EIA has only a yearly price for power plants, delivered. It was $8 to $23 a barrel from 2015 to 2024, and $16 in 2024. It does not follow crude.", plus=16.0, low=0.5, high=1.4),
    "OTHER": replace(_part("BRENT", 0.45, 0.0, 0.90, "BARREL's assumption: half the price of fuel oil. This group mixes sulfur, which is worth little, with slurry oil, which sells close to fuel oil."), formula="Half the fuel oil price"),
    "GASOIL_SALES": _GASOIL,
    FEED + "heavy_gasoils": _GASOIL,
    FEED + "isobutane": _BUTANE,
    FEED + "normal_butane": _BUTANE,
    FEED + "natural_gasoline": _part("GASOLINE_USGC", 0.85, 0.70, 0.95, "BARREL's assumption. No free price exists. Natural gasoline has a lower octane than finished gasoline." + _NEEDS_NONE),
    FEED + "residue": _RESID,
    FEED + "naphtha": _NAPHTHA,
    FEED + "hydrogen": Rule((), "Not priced here", "The operating cost already includes the natural gas to make hydrogen.", plus=0.0),
}
_HUBS = {"P1": ("GASOLINE_NYH", "ULSD_NYH"), "P5": ("GASOLINE_LA", "DIESEL_LA")}
_ONLY_LA = "EIA's only spot prices on the West Coast are those of Los Angeles. BARREL has none for this state, so they stand in."


def padd_of(plant: Plant) -> str:
    """The PADD whose prices a plant uses, or US."""
    if plant.padd:
        return plant.padd
    r = plant.region
    return "P1" if r in ("RD_EC", "RD_AP") else f"P{r[3]}" if r.startswith("RD_") else r


# ---------------------------------------------------------------------------
# Rules for the public edition, which has no spot prices
# ---------------------------------------------------------------------------
#: EIA's averages for the country, named like prices on the board: "US.ULSD".
US = {f"US.{a.id}": a for a in (*O.AVERAGES.values(), *O.FORECAST_ONLY.values())}
_US_ONLY = "This public edition has no spot prices. EIA's average for the whole country in this month stands in, so what is special about this region is missing."


def _us(id: str, share: float = 1.0, low: float = 1.0, high: float = 1.0, reason: str = _US_ONLY, formula: str | None = None) -> Rule:
    name = US[f"US.{id}"].name
    return Rule(((f"US.{id}", share),), formula or (f"US average: {name[0].lower() + name[1:]}" if share == 1 else f"{100 * share:.0f}% of the US average for {US[f'US.{id}'].short}"), reason, low=low / share, high=high / share)


def _public_rules() -> dict[str, Rule]:
    """The same rules on EIA's averages. A stand-in for a product that nobody prices keeps its share and its range."""
    resid, naphtha = _us("RESID"), _us("GASOLINE", 0.90, 0.80, 1.05, _NAPHTHA.reason)
    gasoil = Rule((("US.CRUDE", 0.5), ("US.GASOLINE", 0.25), ("US.ULSD", 0.25)), "Midway between crude and the average of gasoline and diesel, all US averages", _GASOIL.reason, low=0.85, high=1.15)
    butane = _us("PROPANE", 1.20, 1.00, 1.60, _BUTANE.reason, "120% of EIA's forecast for propane")
    same = {"COKE": _COMMON["COKE"], FEED + "hydrogen": _COMMON[FEED + "hydrogen"]}
    return {
        "GASOLINE": _us("GASOLINE"), "JET": _us("JET"), "DISTILLATE": _us("ULSD"), "RESID": resid, "PETCHEM_NAPHTHA": naphtha, "GASOIL_SALES": gasoil,
        "LPG": _us("PROPANE", 1.0, 1.0, 1.5, "EIA's forecast for propane at Mont Belvieu stands for the whole group. Propylene and butanes usually cost more, so this is on the low side.", "EIA's forecast for propane"),
        "ASPHALT": _us("CRUDE", 1.0, 0.70, 1.40, _COMMON["ASPHALT"].reason, "The US average cost of crude"),
        "OTHER": _us("RESID", 0.5, 0.0, 1.0, "BARREL's assumption: half the price of fuel oil. This group mixes sulfur, which is worth little, with slurry oil, which sells close to fuel oil.", "Half the fuel oil price"),
        FEED + "heavy_gasoils": gasoil, FEED + "isobutane": butane, FEED + "normal_butane": butane, FEED + "residue": resid, FEED + "naphtha": naphtha,
        FEED + "natural_gasoline": _us("GASOLINE", 0.85, 0.70, 0.95, _COMMON[FEED + "natural_gasoline"].reason), **same}


def rules_for(repo: Repo, padd: str) -> dict[str, Rule]:
    """The price rules of this edition, with the cost of renewable fuel credits taken out of every stand-in for a product that needs none."""
    known, credit = _public_rules() if repo.edition == "public" else rules(padd), usual_credit(repo)
    return {i: r if i in OWES_CREDITS else _without_credits(r, credit[0].value if credit else None) for i, r in known.items()}


def _without_credits(r: Rule, cost: float | None) -> Rule:
    if abs(r.held) < 1e-9:
        return r
    if cost is None:
        return replace(r, reason=r.reason.replace(_NEEDS_NONE, ""))
    return replace(r, credit=r.held * cost, formula=f"{r.formula}, less ${r.held * cost:.2f} for fuel credits")


def price_name(id: str) -> str:
    """The name of a price on the board, or of one of EIA's averages."""
    return US[id].name if id in US else pricing.PRICES[id].name


def price_key(id: str) -> str:
    """The published series behind it."""
    return US[id].key if id in US else pricing.PRICES[id].key


def rules(padd: str) -> dict[str, Rule]:
    """The price rule of every product and bought feed in a PADD. ``US`` uses Gulf Coast prices."""
    gasoline, diesel = _HUBS.get(padd, ("GASOLINE_USGC", "ULSD_USGC"))
    reason = {"P2": _NO_INLAND, "P4": _NO_INLAND, "US": "The Gulf Coast price stands for the whole country. More than half of US crude runs are on the Gulf Coast."}.get(padd)
    jet = _one("JET_USGC", reason)
    if padd in _HUBS:
        jet = Rule((("JET_USGC", 1.0), (diesel, 1.0), ("ULSD_USGC", -1.0)), f"Gulf Coast jet plus the gap between {pricing.PRICES[diesel].short} and Gulf Coast ULSD",
                   "EIA publishes no free jet price here. Jet and diesel come from the same part of the barrel, so the regional gap of diesel stands in for that of jet.", low=0.93, high=1.07)
    return {"GASOLINE": _one(gasoline, reason), "JET": jet, "DISTILLATE": _one(diesel, reason), **_COMMON}


# ---------------------------------------------------------------------------
# The board on a day
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Board:
    """Published prices in $/bbl: the last day, or an average of the last days."""

    days: int
    price: Mapping[str, float]
    first: Mapping[str, pd.Timestamp]
    last: Mapping[str, pd.Timestamp]
    average: str | None = None              # what the prices are, if they are EIA's averages for a month and not the prices of a day

    @property
    def date(self) -> pd.Timestamp:
        return max(self.last.values())


@remembered(32)
def board(repo: Repo, days: int = 1) -> Board:
    """The price board, averaged over the last ``days`` trading days. The public edition takes EIA's averages for the present month."""
    if repo.edition == "public":
        return _averages(repo)
    rows = {i: s for i in BOARD if len(s := pricing.price(repo, i, "$/bbl").tail(days))}
    missing = [pricing.PRICES[i].name for i in BOARD if i not in rows]
    if missing:
        raise LookupError(f"This dataset has no price yet for {missing[0]}. Choose a later date.")
    return Board(days, {i: float(s.mean()) for i, s in rows.items()}, {i: s.index[0] for i, s in rows.items()}, {i: s.index[-1] for i, s in rows.items()})


def _averages(repo: Repo) -> Board:
    found = {i: O.current(repo, a.id, "$/bbl") for i, a in US.items()}
    if not all(found.values()):
        raise LookupError("This public edition can work out a refinery margin only for the latest date. For a past date it has no price of propane, and no spot prices.")
    month, issued = {x.month for x in found.values()}, O.issued(repo)
    return Board(1, {i: x.value for i, x in found.items()}, {i: x.month for i, x in found.items()}, {i: x.month for i, x in found.items()},
                 f"EIA's US averages for {max(month):%B %Y}, from its outlook of {pricing.day(issued)}")


@remembered(8)
def monthly_board(repo: Repo) -> pd.DataFrame:
    """Monthly averages of the board since 2010, only months in which every price exists."""
    rows = {i: s[s.index >= inputs.FIRST_MONTH] for i in BOARD for s in (pricing.price(repo, i, "$/bbl"),)}
    table = pd.DataFrame({i: s.groupby(s.index + pd.offsets.MonthEnd(0)).mean() for i, s in rows.items()}).dropna()
    return table


@remembered(8)
def usual_move(repo: Repo) -> dict[str, float]:
    """Standard deviation of the change of each board price over 21 trading days, from the last 252 such changes. $/bbl."""
    if repo.edition == "public":
        return dict.fromkeys(US, float("nan"))                  # a monthly average has no daily moves
    out = {}
    for i in BOARD:
        s = pricing.price(repo, i, "$/bbl").tail(pricing.TRADING_DAYS + MONTH).to_numpy(dtype=float)
        out[i] = float(np.std(s[MONTH:] - s[:-MONTH], ddof=1)) if len(s) > 2 * MONTH else float("nan")
    return out


# ---------------------------------------------------------------------------
# Crude
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CrudeGap:
    """What refiners of a PADD pay for crude against WTI, or against the average of all US refiners in the public edition."""

    padd: str
    gap: float                              # $/bbl, average of the last 12 published months
    first: pd.Timestamp | None
    last: pd.Timestamp | None
    reported: float | None                  # EIA's cost in the last published month
    miss: float | None                      # how far this rule has been from the cost that EIA reported later, on average since 2015
    ref: str | None                         # EIA's page of the series


@remembered(32)
def crude_gap(repo: Repo, padd: str) -> CrudeGap:
    """The usual gap between the crude cost of a PADD and WTI, and how well it has predicted the cost."""
    stored = inputs.load()
    cost = stored.get("crude_cost", padd, repo.as_of) if stored else pd.Series(dtype=float)
    if cost.empty:
        return CrudeGap(padd, 0.0, None, None, None, None, None)
    base = stored.get("crude_cost", "US", repo.as_of) if repo.edition == "public" else monthly_board(repo)["WTI"]
    gap = (cost - base).dropna()
    if gap.empty:
        return CrudeGap(padd, 0.0, None, None, None, None, None)
    usual = gap.rolling(COST_MONTHS).mean()
    miss = (gap - usual.shift(COST_DELAY)).dropna()
    miss = miss[miss.index >= "2015"]
    used = gap.tail(COST_MONTHS)
    return CrudeGap(padd, float(used.mean()), used.index[0], used.index[-1], float(cost.iloc[-1]), float(miss.abs().mean()) if len(miss) >= 24 else None, stored.url("crude_cost", padd))


def crude_rule(repo: Repo, padd: str, quality: float = 0.0) -> Rule:
    """The price of crude before transport: WTI plus the usual gap, without the tariff that has its own line."""
    g, route = crude_gap(repo, padd), usual_route(padd)
    if repo.edition == "public":
        return _public_crude(padd, g, route, quality)
    if g.last is None:
        return Rule((("WTI", 1.0),), "WTI", "EIA's refiner crude cost is not in the store for this date, so WTI stands in. The quality of the crude is missing." + ("" if inputs.load() else f" {inputs.NOT_BUILT}"))
    gap = g.gap + quality - route.cost.span.mid
    text = f"WTI {'plus' if gap >= 0 else 'minus'} ${abs(gap):.2f}"
    reason = (f"EIA reports what refiners paid for crude about two months late. Over the 12 months to {g.last:%B %Y}, refiners {process.in_place(padd)} paid ${abs(g.gap):.2f} a barrel {'more' if g.gap >= 0 else 'less'} than WTI, "
              f"delivered. BARREL takes ${route.cost.span.mid:.2f} of transport out of that and shows it on its own line.")
    if g.miss is not None:
        reason += f" Since 2015, this rule missed the reported cost by ${g.miss:.2f} a barrel on average."
    if quality:
        reason += _quality_text(quality)
    return Rule((("WTI", 1.0),), text, reason, plus=gap)


def _quality_text(quality: float) -> str:
    return f" By EIA's import prices for each gravity, this crude costs ${abs(quality):.2f} {'less' if quality < 0 else 'more'} than the region's average crude, which is a mix of heavy and light."


def _public_crude(padd: str, g: CrudeGap, route: logistics.Route, quality: float) -> Rule:
    """The average cost of crude to US refiners plus the usual gap of the region, without the tariff that has its own line."""
    way = route.cost.span.mid
    if g.last is None:
        return Rule((("US.CRUDE", 1.0),), "US average cost of crude", "EIA's refiner crude cost by region is not in the store for this date, so the average of all US refiners stands in.", plus=quality - way)
    gap = g.gap + quality - way
    reason = (f"EIA's outlook gives what all US refiners pay for crude this month. Over the 12 months to {g.last:%B %Y}, refiners {process.in_place(padd)} paid ${abs(g.gap):.2f} a barrel {'more' if g.gap >= 0 else 'less'} than that average, "
              f"delivered. BARREL adds this gap, takes ${way:.2f} of transport out and shows it on its own line.")
    if g.miss is not None:
        reason += f" Since 2015, the gap of the region missed the reported one by ${g.miss:.2f} a barrel on average."
    if quality:
        reason += _quality_text(quality)
    return Rule((("US.CRUDE", 1.0),), f"US average cost {'plus' if gap >= 0 else 'minus'} ${abs(gap):.2f}", reason, plus=gap)


#: A common way for crude into each region, from the transport file. BARREL's choice. The user can take any other route or type a cost.
USUAL_ROUTE = {"P1": "P3-P1-SHIP-HOUSTON-PHILADELPHIA-JA", "P2": "CAW-P2-PIPE-ENBRIDGE-HARDISTY-CHICAGO", "P3": "P2-P3-PIPE-MARKETLINK-CUSHING-HOUSTON", "P4": "CAW-P4-PIPE-EXPRESS-HARDISTY-CASPER",
               "P5": "LA-P5-SHIP-ESMERALDAS-SANFRANCISCO-CRUDE"}


def usual_route(padd: str) -> logistics.Route:
    """The route whose tariff stands for crude transport into a PADD. The US uses the Gulf Coast's, like its prices."""
    return logistics.book().routes[USUAL_ROUTE.get(padd, USUAL_ROUTE["P3"])]


def routes(padd: str) -> list[logistics.Route]:
    """Every crude route in the transport file that ends in a PADD, cheapest first."""
    to = padd if padd in USUAL_ROUTE else "P3"
    return sorted((r for r in logistics.book().routes.values() if r.destination_region == to and r.origin_region != to and "CRUDE" in r.products), key=lambda r: r.cost.span.mid)


def route_name(r: logistics.Route) -> str:
    """Like "Cushing, OK to Houston, TX by pipeline"."""
    ship = "by barge" if r.barge else {"jones_act": "by US ship", "waiver": "by foreign ship under the waiver"}.get(r.flag or "", "by ship")
    how = {"pipeline": "by pipeline", "rail": "by train", "marine": ship, "truck": "by truck"}[r.mode]
    return f"{logistics.book().place_name(r.origin)} to {logistics.book().place_name(r.destination)} {how}"


# ---------------------------------------------------------------------------
# Energy
# ---------------------------------------------------------------------------
GAS, POWER = "STEO.NGICUUS.M", "STEO.ESICUUS.M"     # EIA's outlook: what industrial users in the US pay


@dataclass(frozen=True)
class EnergyPrice:
    """What industrial users pay for natural gas, in $ per thousand cubic feet, and for power, in cents per kWh."""

    gas: float
    power: float
    gas_2025: float
    power_2025: float
    month: pd.Timestamp | None              # None: the outlook is missing, so the prices of 2025 stand in


@remembered(32)
def energy_price(repo: Repo) -> EnergyPrice:
    """Prices of this month from EIA's outlook. The outlook is an estimate for the last months, because EIA reports these prices late."""
    listed = process.library().raw["operating_costs"]["energy_prices_2025"]
    gas_2025, power_2025 = float(listed["natural_gas"]["mid"]), float(listed["power"]["mid"])
    try:
        rows = repo.table("steo_obs", source_series_id=[GAS, POWER])
        wide = rows.assign(source_series_id=rows["source_series_id"].astype(str)).pivot_table(index="period", columns="source_series_id", values="value").dropna()
        now, own = wide[wide.index <= board(repo).date + pd.offsets.MonthEnd(0)].iloc[-1], wide[wide.index.year == calibration.SET_YEAR]
        year = own.mean() if len(own) == 12 else {GAS: gas_2025, POWER: power_2025}         # a past view may end before that year
        return EnergyPrice(float(now[GAS]), float(now[POWER]), float(year[GAS]), float(year[POWER]), now.name)
    except (KeyError, OSError, FileNotFoundError, IndexError):
        return EnergyPrice(gas_2025, power_2025, gas_2025, power_2025, None)


@dataclass(frozen=True)
class EnergyUse:
    """Bought energy for each barrel of crude: thousand cubic feet of gas and kWh of power. The fuel that the plant makes itself is not in it."""

    gas: float
    power: float

    def cost(self, gas: float, power: float) -> float:
        return self.gas * gas + self.power * power / 100


def energy_use(usual: Result) -> EnergyUse:
    """The average US plant's bought energy, scaled by the energy that the units of this plant need.

    EIA publishes what all US refineries bought. A plant with more units needs more. The rule assumes that each plant makes
    the same share of its energy itself. Bought steam counts as the gas to make it.
    """
    raw = process.library().raw["operating_costs"]
    built, price = raw["variable_cost_build_up"]["values"], raw["energy_prices_2025"]["natural_gas"]["mid"]
    need = sum(u.charge * process.library().units[u.id]["energy_use"]["mid"] for u in usual.units) / usual.balance.feed
    scale = need / raw["energy_use"]["by_archetype"]["us_average"]["mid"]
    return EnergyUse(scale * (built["natural_gas_fuel"] + built["natural_gas_for_hydrogen"] + built["purchased_steam"]) / price, scale * raw["energy_use"]["purchased_power_kwh"]["mid"])


#: Bands of EIA's import prices and the gravity that stands for each, degrees API.
BAND_MIDDLE = {"20_or_less": 17.0, "20_to_25": 22.5, "25_to_30": 27.5, "30_to_35": 32.5}
#: Parts of an average crude in the process file, and the crude whose assay gives the gravity of each. The file gives the last three in words.
PART_ASSAY = {"heavy_canadian": "heavy_canadian", "medium_sour_gulf": "medium_sour", "medium_30_35": "medium_sweet", "sour_30_35": "medium_sour_spr", "sweet_35_40": "light_sweet_spr", "light_shale": "light_sweet"}
PART_GRAVITY = {"california_heavy": 17.4, "ultra_light": 46.5, "condensate": 55.6}


@remembered(8)
def _discounts(repo: Repo) -> pd.DataFrame:
    """Landed cost of imported crude in each gravity band against crude of 30 to 35 degrees, month by month. $/bbl.

    Only crude below 35 degrees. EIA's import prices show no steady premium above that, and they do not separate sulfur.
    """
    stored = inputs.load()
    if stored is None:
        return pd.DataFrame(columns=list(BAND_MIDDLE), dtype=float)
    table = pd.DataFrame({b: stored.get(f"landed_cost.{b}", "US", repo.as_of) for b in BAND_MIDDLE}).dropna()
    return table.sub(table["30_to_35"], axis=0)


@remembered(8)
def gravity_curve(repo: Repo) -> tuple[tuple[float, float], ...]:
    """The same as an average of the last 12 published months, by gravity. Empty without EIA's import prices."""
    table = _discounts(repo).tail(COST_MONTHS)
    return tuple((BAND_MIDDLE[b], float(table[b].mean())) for b in table) if len(table) == COST_MONTHS else ()


def bands(record: dict) -> np.ndarray:
    """How a crude divides among the gravity bands, in shares that add up to 1.

    An average crude is a mix, and each barrel in it has a price of its own. So its parts count one by one. With a fifth of
    heavy crude in it, a mix costs less than a single crude of the same average gravity.
    """
    crudes, middle = process.library().crudes, list(BAND_MIDDLE.values())
    parts = record.get("blend_weights_pct") or {None: 100.0}

    def gravity(part: str | None) -> float:
        return PART_GRAVITY[part] if part in PART_GRAVITY else (record if part is None else crudes[PART_ASSAY.get(part, part)])["api_gravity"]["mid"]

    out = sum(w * np.array([np.interp(gravity(part), middle, one) for one in np.eye(len(middle))]) for part, w in parts.items())
    return out / out.sum()


def _priced(repo: Repo, shares: np.ndarray) -> float:
    """What a difference in gravity bands costs, by import prices of the last 12 published months. $/bbl."""
    curve = gravity_curve(repo)
    return round(float(shares @ np.array([y for _, y in curve])), 2) if curve else 0.0


def discount(repo: Repo, record: dict, against: dict) -> float:
    """What a crude costs against another one. Negative if it is cheaper."""
    return _priced(repo, bands(record) - bands(against))


@remembered(16)
def _average_bands(repo: Repo, padd: str, single: bool) -> np.ndarray:
    """The gravity bands of the crude whose cost EIA reports for a PADD: its average crude.

    For a ``single`` refinery it is the crude of all refineries that run, each with the mix that BARREL estimates for it. EIA's
    cost is the average of what they pay, so all of them together must pay it, no more and no less.
    """
    lib, rows = process.library(), process.capacities(repo) if single else None
    sites = [p for p in process.sites(repo).values() if p.padd == padd and p.idle_kbd < p.calendar_kbd and not rows.at[p.id, "closed"]] if single else []
    if not sites:
        return bands(lib.crudes[lib.regions[padd]["crude_id"]])
    size = np.array([p.calendar_kbd for p in sites])
    return size @ np.array([bands(process.crude_record(p)) for p in sites]) / size.sum()


def quality_gap(repo: Repo, gravity: float, usual_gravity: float) -> float:
    """What a single crude of one gravity costs against a single crude of another, from import prices. $/bbl."""
    curve = gravity_curve(repo)
    if not curve:
        return 0.0
    at = lambda g: float(np.interp(g, [x for x, _ in curve], [y for _, y in curve]))
    return round(at(gravity) - at(usual_gravity), 2)


# ---------------------------------------------------------------------------
# Renewable fuel credits
# ---------------------------------------------------------------------------
CREDIT_FILE = Path(__file__).with_name("credit_costs.json")


@dataclass(frozen=True)
class Credit:
    """What renewable fuel credits (RINs) cost for each barrel of gasoline and diesel in one period."""

    first: pd.Period                        # months
    last: pd.Period
    value: float                            # $/bbl
    source_id: str                          # in the process file

    @property
    def months(self) -> int:
        return (self.last - self.first).n + 1


@lru_cache(maxsize=2)
def _credits(path: Path, changed: int) -> tuple[Credit, ...]:
    return tuple(Credit(pd.Period(r["first"], "M"), pd.Period(r["last"], "M"), float(r["value"]), r["source_id"]) for r in json.loads(path.read_text(encoding="utf-8"))["periods"])


def credits(repo: Repo) -> tuple[Credit, ...]:
    """Every quarter and year whose figure was out at the date of this view."""
    return tuple(c for c in _credits(CREDIT_FILE, CREDIT_FILE.stat().st_mtime_ns) if calibration.was_out(repo, c.source_id))


def usual_credit(repo: Repo) -> tuple[Credit, float, float] | None:
    """The newest quarter, with the lowest and the highest of the last four. None if nothing was out yet."""
    quarters = sorted((c for c in credits(repo) if c.months == 3), key=lambda c: c.last)[-4:]
    return (quarters[-1], min(c.value for c in quarters), max(c.value for c in quarters)) if quarters else None


# ---------------------------------------------------------------------------
# Edits and costs
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Edits:
    """What the user changed. Everything left out keeps its usual value."""

    prices: Mapping[str, float] = field(default_factory=dict)       # item: $/bbl
    yields: Mapping[str, float] = field(default_factory=dict)       # product: percent of crude
    operating: float | None = None                                  # $/bbl of total feed at the usual load and the energy prices of 2025
    variable_pct: float | None = None                               # share of it that moves with throughput
    transport: float | None = None                                  # from the market to the refinery, $/bbl of crude
    gas: float | None = None                                        # $ per thousand cubic feet
    power: float | None = None                                      # cents per kWh
    turnaround: float = 0.0                                         # money set aside for large maintenance, $/bbl of total feed
    days: int = 1                                                   # trading days to average
    credits: float | None = None                                    # renewable fuel credits, $/bbl of gasoline and diesel

    @property
    def any(self) -> bool:
        return bool(self.prices or self.yields or self.turnaround) or any(x is not None for x in (self.operating, self.variable_pct, self.transport, self.gas, self.power, self.credits))


@dataclass(frozen=True)
class Cost:
    """One cost setting with its range and source."""

    id: str
    name: str
    value: float
    usual: float
    low: float | None
    high: float | None
    unit: str
    source: str | None                      # id in the process file or in the transport file
    note: str
    basis: str = "assumption"               # assumption | tariff | derived | outlook | owner

    @property
    def yours(self) -> bool:
        return self.value != self.usual


def costs(repo: Repo, plant: Plant, edits: Edits = Edits()) -> dict[str, Cost]:
    """Every cost setting of a plant, with the user's own values on top."""
    d = process.library().raw["operating_costs"]["defaults"]
    by_type = d["cash_operating_cost_by_archetype"]
    v = by_type.get(plant.id) if plant.kind == "type" else None
    if v is None:
        padd = padd_of(plant)
        v = by_type["us_average"] if plant.kind == "type" and padd == "US" else d["cash_operating_cost_by_region"].get(padd, by_type["us_average"])
    own = _owner_cost(repo, plant)
    v = own or v
    share, turnaround = d["variable_share"], d["turnaround_reserve"]
    row = lambda i, name, given, usual, rec, note, basis="assumption": Cost(i, name, usual if given is None else float(given), usual, rec.get("low"), rec.get("high"), rec["unit"].replace("US dollars per barrel", "$/bbl"), rec.get("source_id"), note, basis)
    way, energy = usual_route(padd_of(plant)), energy_price(repo)
    span, when = way.cost.span, f"EIA's outlook for {energy.month:%B %Y}" if energy.month is not None else "The average of 2025, because EIA's outlook is not in this view"
    tariff = {"low": span.low, "high": span.high, "unit": "$/bbl of crude", "source_id": way.cost.source_ids[0] if way.cost.source_ids else None}
    return {
        "transport": row("transport", "Transport of crude to the refinery", edits.transport, span.mid, tariff, f"{route_name(way)}. {logistics.BASIS[way.cost.basis]}. A common way into the region, chosen by BARREL.", way.cost.basis),
        "gas": row("gas", "Natural gas", edits.gas, energy.gas, {"unit": "$/thousand cubic feet"}, f"{when}, average for industrial users in the US. Large refineries often pay less.", "outlook"),
        "power": row("power", "Electric power", edits.power, energy.power, {"unit": "cents per kWh"}, f"{when}, average for industrial users in the US.", "outlook"),
        "operating": row("operating", "Cash operating cost at the energy prices of 2025", edits.operating, float(v["mid"]), v, v["note"], "owner" if own else "assumption"),
        "variable_pct": row("variable_pct", "Share of it that moves with throughput", edits.variable_pct, float(share["mid"]), share, share["note"]),
        "turnaround": row("turnaround", "Money set aside for large maintenance", edits.turnaround, 0.0, {**turnaround, "low": 0.0}, f"Left out unless you add it. {turnaround['note']}"),
        "credits": _credit_cost(repo, edits.credits),
    }


def _owner_cost(repo: Repo, plant: Plant) -> dict | None:
    """The operating cost that the owner of one refinery publishes, in the form of the process file. Better than the average of a region."""
    report = calibration.owner_reports(repo).get(plant.id) if plant.kind == "refinery" else None
    year = report.usual_year if report else None
    if year is None:
        return None
    paid = [y.cost for y in report.years if y.cost is not None]
    note = f"{report.owner} reports this for the refinery in {year.year}." + (f" It was ${report.years[0].cost:.2f} in {report.years[0].year}, when a long stop spread the cost over fewer barrels." if year is not report.years[0] else "")
    return {"low": min(paid), "mid": year.cost, "high": max(paid), "unit": "US dollars per barrel of total feed", "source_id": report.source_id, "note": note}


def _credit_cost(repo: Repo, given: float | None) -> Cost:
    name, unit, known = "Renewable fuel credits (RINs)", "$/bbl of gasoline and diesel", usual_credit(repo)
    if known is None:
        return Cost("credits", name, 0.0 if given is None else float(given), 0.0, None, None, unit, None, "BARREL has no figure for this date, so it counts nothing. The real margin is lower by this cost.")
    c, low, high = known
    note = (f"What Valero worked out for the {('first', 'second', 'third', 'fourth')[c.last.quarter - 1]} quarter of {c.last.year}, the newest figure in BARREL. The range holds the last four quarters. "
            "The spot prices hold this cost, so it counts for every barrel of gasoline and diesel. EPA can excuse small refineries.")
    return Cost("credits", name, c.value if given is None else float(given), c.value, low, high, unit, c.source_id, note)


@dataclass(frozen=True)
class Upkeep:
    """What it costs to run a plant, in $/bbl of total feed at the usual load, split into energy and the rest, and into what moves and what stays."""

    energy_moves: float
    energy_stays: float
    other_moves: float
    other_stays: float                      # with the money for large maintenance

    @property
    def moves(self) -> float:
        return self.energy_moves + self.other_moves

    @property
    def stays(self) -> float:
        return self.energy_stays + self.other_stays


def upkeep(repo: Repo, usual: Result, cost: Mapping[str, Cost]) -> Upkeep:
    """Take the energy of 2025 out of the reported cost and put the energy of the chosen prices in. Energy is the first cost to fall when the plant slows down."""
    use, price = energy_use(usual), energy_price(repo)
    per_feed = usual.balance.feed / total_feed(usual)
    total = cost["operating"].value
    before = min(total, per_feed * use.cost(price.gas_2025, price.power_2025))
    now = per_feed * use.cost(cost["gas"].value, cost["power"].value)
    moving, other = total * cost["variable_pct"].value / 100, total - before
    part = min(1.0, moving / before) if before > 0 else 0.0
    rest = max(0.0, moving - before)
    return Upkeep(part * now, (1 - part) * now, rest, other - rest + cost["turnaround"].value)


# ---------------------------------------------------------------------------
# Prices in use
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Price:
    """One price in use, $/bbl."""

    item: str
    name: str
    value: float
    usual: float                            # before the user's edit
    low: float | None
    high: float | None
    kind: str                               # published | proxy | yours
    formula: str
    reason: str | None
    legs: tuple[tuple[str, float], ...]     # board prices behind it
    date: pd.Timestamp | None

    @property
    def cents_per_gallon(self) -> float:
        return 100 * self.value / GALLONS_PER_BARREL


def item_name(item: str) -> str:
    return "Crude oil" if item == CRUDE else FEEDS[item[len(FEED):]] if item.startswith(FEED) else PRODUCTS[item]


@dataclass(frozen=True)
class Book:
    """Every price rule of a plant on one board, with the user's own prices on top."""

    padd: str
    rule: Mapping[str, Rule]
    board: Board
    own: Mapping[str, float]
    quality: float = 0.0                    # what the crude in use costs against the average crude of the PADD, $/bbl
    bands: tuple[float, ...] = ()           # the gravity bands of the crude in use less those of the average crude. For the past, when the gaps between them were others

    def usual(self, item: str, price: Mapping[str, float] | None = None) -> float:
        r, p = self.rule[item], price or self.board.price
        return r.plus - r.credit + sum(w * p[i] for i, w in r.legs)

    def value(self, item: str, price: Mapping[str, float] | None = None) -> float:
        return float(self.own[item]) if item in self.own else self.usual(item, price)

    def line(self, item: str) -> Price:
        r, usual = self.rule[item], self.usual(item)
        kind = "yours" if item in self.own else "proxy" if r.proxy else "published"
        dates = [self.board.last[i] for i, _ in r.legs]
        ranged = r.proxy and (r.low, r.high) != (1.0, 1.0)
        return Price(item, item_name(item), self.value(item), usual, usual * r.low if ranged else None, usual * r.high if ranged else None, kind, r.formula, r.reason, r.legs, min(dates) if dates else None)


def book(repo: Repo, plant: Plant, record: dict | None = None, edits: Edits = Edits()) -> Book:
    """The prices for a plant and the crude it runs. ``record`` is the crude in the process file. None: the usual crude."""
    padd, single = padd_of(plant), plant.kind == "refinery"
    unknown = [i for i in edits.prices if i != CRUDE and i not in _COMMON and i not in PRODUCTS]
    if unknown:
        raise ValueError(f"There is no price called {unknown[0][:40]}. The economics page lists every price that you can change.")
    if any(not -1000 < x < 10_000 for x in edits.prices.values()):
        raise ValueError("A price must be a number in dollars a barrel, below 10,000.")
    record, known = record or process.crude_record(plant), rules_for(repo, padd)
    if padd == "P5" and single and repo.edition != "public" and process.capacities(repo).at[plant.id, "state"] != "CA":
        known |= {p: replace(known[p], reason=_ONLY_LA) for p in ("GASOLINE", "DISTILLATE")}
    against = bands(record) - _average_bands(repo, padd, single)       # EIA reports the cost of crude by PADD, so the cost belongs to the average crude of the PADD
    quality = _priced(repo, against)
    return Book(padd, {**known, CRUDE: crude_rule(repo, padd, quality)}, board(repo, edits.days), dict(edits.prices), quality, tuple(against))


# ---------------------------------------------------------------------------
# Money
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    """One product or feed: its volume and what it is worth."""

    id: str
    kbd: float
    price: float                            # $/bbl
    per_barrel: float                       # $/bbl of crude. Feeds count as positive numbers

    @property
    def thousand_dollars(self) -> float:
        return self.kbd * self.price


@dataclass(frozen=True)
class Worth:
    """The money in one run. ``per`` holds $/bbl of crude, ``day`` thousand dollars a day."""

    crude_kbd: float
    feed_kbd: float                         # crude and other feeds, the basis on which companies report
    products: tuple[Item, ...]
    feeds: tuple[Item, ...]                 # bought feeds, without crude
    day: Mapping[str, float]

    @property
    def per(self) -> dict[str, float]:
        return {k: v / self.crude_kbd for k, v in self.day.items()}

    @property
    def per_feed(self) -> dict[str, float]:
        return {k: v / self.feed_kbd for k, v in self.day.items()}


#: Lines of the result, from the top to the bottom.
LINES: dict[str, str] = {
    "product_worth": "Gross product worth", "crude": "Crude, before transport", "transport": "Transport of crude", "feeds": "Other feeds", "gross_margin": "Gross margin", "variable_cost": "Costs that move with throughput",
    "contribution_margin": "Contribution margin", "fixed_cost": "Costs that stay", "cash_margin": "Cash margin", "energy": "Of these costs: bought gas, power and steam", "credits": "Of these costs: renewable fuel credits",
}
PARTS = ("energy", "credits")               # lines that are a part of the costs above them


def volumes(result: Result, edits: Edits = Edits()) -> dict[str, float]:
    """Products in kb/d, with the user's own yields in place of the model's."""
    unknown = [p for p in edits.yields if p not in PRODUCTS]
    if unknown:
        raise ValueError(f"There is no product called {unknown[0][:40]}.")
    if any(not 0 <= y <= 150 for y in edits.yields.values()):
        raise ValueError("A yield must be between 0% and 150% of crude.")
    return {p: edits.yields[p] / 100 * result.balance.feed if p in edits.yields else x for p, x in result.products.items()}


@dataclass(frozen=True)
class Terms:
    """Everything that turns the volumes of a run into money."""

    prices: Book
    keep: Upkeep
    transport: float                        # $/bbl of crude
    usual_feed: float                       # total feed at the usual load, kb/d. It sets the costs that stay
    edits: Edits
    credits: float = 0.0                    # $/bbl of gasoline and diesel


def terms(repo: Repo, plant: Plant, usual: Result, edits: Edits, crude: str | None = None) -> Terms:
    cost = costs(repo, plant, edits)
    return Terms(book(repo, plant, process.crude_record(plant, crude), edits), upkeep(repo, usual, cost), cost["transport"].value, total_feed(usual), edits, cost["credits"].value)


LEAST_CRUDE = 0.01          # share of the usual feed. Below it, the money of bought feeds divided by the little crude that is left gives absurd figures


def worth(result: Result, t: Terms, price: Mapping[str, float] | None = None) -> Worth:
    """Price one run. ``price`` replaces the board."""
    crude, feed = result.balance.feed, total_feed(result)
    if not crude > LEAST_CRUDE * t.usual_feed:
        raise ValueError("The plant runs no crude with these settings, or almost none, so there is no margin per barrel.")
    line = lambda item, i, kbd: Item(i, kbd, x := t.prices.value(item, price), kbd * x / crude)
    products = tuple(line(p, p, kbd) for p, kbd in volumes(result, t.edits).items())
    feeds = tuple(line(FEED + f, f, kbd) for f, kbd in result.purchased.items())
    made, bought = sum(x.thousand_dollars for x in products), sum(x.thousand_dollars for x in feeds)
    owed = t.credits * sum(x.kbd for x in products if x.id in OWES_CREDITS)
    oil, way, variable, fixed = crude * t.prices.value(CRUDE, price), crude * t.transport, t.keep.moves * feed + owed, t.keep.stays * t.usual_feed
    gross = made - oil - way - bought
    return Worth(crude, feed, products, feeds, {
        "product_worth": made, "crude": oil, "transport": way, "feeds": bought, "gross_margin": gross, "variable_cost": variable, "contribution_margin": gross - variable, "fixed_cost": fixed,
        "cash_margin": gross - variable - fixed, "energy": t.keep.energy_moves * feed + t.keep.energy_stays * t.usual_feed, "credits": owed})


# ---------------------------------------------------------------------------
# What moves the margin
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Sensitivity:
    """What a price does to the margin, found by pricing the run again."""

    id: str                                 # board price, or the item that the user or a fixed price sets
    name: str
    follows: tuple[str, ...]                # items that move with it
    per_dollar: float                       # change of the margin, $/bbl of crude, when the price rises by $1/bbl
    usual_move: float | None                # normal size of a move in a month, $/bbl
    effect: float | None                    # change of the margin with that move, $/bbl of crude


def sensitivities(repo: Repo, result: Result, t: Terms) -> tuple[Sensitivity, ...]:
    """Raise each price by a dollar and work out the margin again. Proxies follow the published price that they rest on."""
    prices, start = t.prices, worth(result, t).per["gross_margin"]
    used = [CRUDE, *(p for p, x in volumes(result, t.edits).items() if x > 1e-9), *(FEED + f for f, x in result.purchased.items() if x > 1e-9 and f != "hydrogen")]
    moves, out = usual_move(repo), []
    for i in prices.board.price:
        follows = tuple(item for item in used if item not in prices.own and any(leg == i for leg, _ in prices.rule[item].legs))
        if follows:
            up = worth(result, t, {**prices.board.price, i: prices.board.price[i] + 1}).per["gross_margin"] - start
            size = moves[i] if np.isfinite(moves[i]) else None
            out.append(Sensitivity(i, price_name(i), follows, up, size, up * size if size is not None else None))
    for item in used:
        if item in prices.own or not prices.rule[item].legs:
            higher = replace(t, prices=replace(prices, own={**prices.own, item: prices.value(item) + 1}))
            out.append(Sensitivity(item, item_name(item), (item,), worth(result, higher).per["gross_margin"] - start, None, None))
    return tuple(sorted(out, key=lambda s: -abs(s.effect if s.effect is not None else s.per_dollar)))


@dataclass(frozen=True)
class CrudeWorth:
    """One crude in this plant, $/bbl of crude. The plant runs the same volume of it with all units at work."""

    id: str
    name: str
    gravity: float
    sulfur: float
    product_worth: float
    worth: float                            # the most that the plant can pay for it against its usual crude
    paid: float | None                      # what importers paid for this gravity against the usual one
    margin: float                           # gross margin if it costs the same as the usual crude
    margin_paid: float | None               # gross margin at the price that importers paid


SHOWN_CRUDES = ("light_sweet", "light_sweet_spr", "medium_sweet", "alaska_north_slope", "medium_sour_spr", "medium_sour", "heavy_canadian", "heavy_latin_american_maya")


def _same_plant(settings: Settings) -> dict[str, float]:
    """The user's process settings without those that belong to one crude."""
    return {k: v for k, v in settings.overrides.items() if not k.startswith(("cut.", "swing.")) and k != "residue_carbon"}


def crude_worths(repo: Repo, plant: Plant, settings: Settings, t: Terms) -> tuple[CrudeWorth, ...]:
    """Run the plant on each crude at the same rate, with all units at work, and compare what is left after other feeds and moving costs."""
    given, usual = _same_plant(settings), process.crude_record(plant)
    start = t.prices.usual(CRUDE) - t.prices.quality + _priced(repo, bands(usual) - _average_bands(repo, t.prices.padd, plant.kind == "refinery"))          # what the usual crude of this plant costs
    price = replace(t, prices=replace(t.prices, own={**t.prices.own, CRUDE: t.prices.own.get(CRUDE, start)}))

    def left(crude: str | None) -> dict[str, float]:
        return worth(process.rerun(plant, Settings(settings.utilization, crude, {}, given)), price).per

    base, out = left(None), []
    for c in SHOWN_CRUDES:
        record, own = process.library().crudes[c], left(c)
        gravity = record["api_gravity"]["mid"]
        paid = discount(repo, record, usual) if gravity_curve(repo) and gravity < BAND_MIDDLE["30_to_35"] else None
        out.append(CrudeWorth(c, record["name"], gravity, record["sulfur_wt_pct"]["mid"], own["product_worth"], own["contribution_margin"] - base["contribution_margin"], paid, own["gross_margin"],
                              own["gross_margin"] - paid if paid is not None else None))
    return tuple(out)


@dataclass(frozen=True)
class Quality:
    """What a small change in the quality of the crude does, at the same crude price."""

    id: str                                 # gravity | sulfur
    name: str
    now: float
    step: float
    unit: str
    product_worth: float                    # change, $/bbl of crude
    worth: float                            # change of the contribution margin, $/bbl of crude
    paid: float | None                      # what importers paid for the same change of gravity
    note: str


def quality(repo: Repo, plant: Plant, settings: Settings, t: Terms) -> tuple[Quality, ...]:
    """Make the crude one degree lighter, or a tenth of a point more sour, and run the plant again."""
    record, given = process.crude_record(plant, settings.crude), _same_plant(settings)
    gravity, sulfur = record["api_gravity"]["mid"], record["sulfur_wt_pct"]["mid"]

    def left(g: float, s: float) -> dict[str, float]:
        return worth(process.rerun(plant, Settings(settings.utilization, settings.crude, {}, {**given, **calibration.moved_crude(record, g, s)})), t).per

    base = left(gravity, sulfur)
    change = lambda x: (x["product_worth"] - base["product_worth"], x["contribution_margin"] - base["contribution_margin"])
    paid, note = None, "Lighter crude holds less residue and more naphtha. The sulfur stays the same."
    if gravity_curve(repo) and record.get("blend_weights_pct"):         # a mix becomes lighter when light crude takes the place of heavy crude
        heavy, light = (process.library().crudes[c] for c in (process.HEAVY_CRUDE, process.LIGHT_CRUDE))
        paid = round(discount(repo, light, heavy) / (light["api_gravity"]["mid"] - heavy["api_gravity"]["mid"]), 2)
        note += " What importers paid is the gap between heavy sour and light crude, for each degree."
    elif gravity_curve(repo) and gravity < BAND_MIDDLE["30_to_35"]:
        paid = quality_gap(repo, gravity + 1, gravity)
    return (
        Quality("gravity", "One degree lighter", gravity, 1.0, "degrees API", *change(left(gravity + 1, sulfur)), paid, note),
        Quality("sulfur", "0.1 points more sulfur", sulfur, 0.1, "weight %", *change(left(gravity, sulfur + 0.1)), None,
                "The model sees sulfur only through the cuts of crudes that hold more of it. It leaves out the cost of taking the sulfur out, so the real effect is worse."),
    )


@dataclass(frozen=True)
class History:
    """Gross margin of this plant's yields at the prices of past months, $/bbl of crude."""

    months: tuple[pd.Timestamp, ...]
    margin: tuple[float, ...]
    percentile: float | None                # share of the months of the last ten years below the margin to compare


@remembered(16)
def _past(repo: Repo, padd: str) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], np.ndarray]:
    """Monthly board prices as arrays, and the crude cost that EIA reported for each of these months. NaN where it has not."""
    table, stored = monthly_board(repo), inputs.load()
    cost = stored.get("crude_cost", padd, repo.as_of) if stored is not None else pd.Series(dtype=float)
    return table.index, {i: table[i].to_numpy(dtype=float) for i in table}, cost.reindex(table.index).to_numpy(dtype=float) if len(cost) else np.full(len(table), np.nan)


def history(repo: Repo, result: Result, prices: Book, now: float | None = None, edits: Edits = Edits()) -> History:
    """The volumes of a run at past prices, before renewable fuel credits. Months for which EIA has published the crude cost use it. Later months use the rule.

    ``now`` is the gross margin that the reader sees, with all of his own figures. Only that one may be compared with the past.
    No past price loses the cost of credits, also not a stand-in, because its size is unknown before 2024. The public edition
    has no past price of propane, so it has no such history.
    """
    if repo.edition == "public":
        return History((), (), None)
    months, board_price, reported = _past(repo, prices.padd)
    if not len(months):
        return History((), (), None)
    at = lambda item, price: prices.rule[item].plus + sum(w * price[i] for i, w in prices.rule[item].legs)
    made = volumes(result, edits)
    left = lambda price: (sum(at(p, price) * x for p, x in made.items()) - sum(at(FEED + f, price) * x for f, x in result.purchased.items())) / result.balance.feed
    way = usual_route(prices.padd).cost.span.mid if crude_gap(repo, prices.padd).last is not None else 0.0
    then = _discounts(repo).rolling(COST_MONTHS, min_periods=1).mean().reindex(months).ffill().fillna(0.0).to_numpy(dtype=float)        # heavy crude was not always as cheap as today
    crude = np.where(np.isnan(reported), at(CRUDE, board_price) + way, reported + (then @ np.array(prices.bands) if prices.bands else prices.quality))
    margin = left(board_price) - crude
    last = margin[months >= months[-1] - pd.DateOffset(years=10)]
    return History(tuple(months), tuple(float(m) for m in margin), float(100 * (last < now).mean()) if now is not None and len(last) >= 24 else None)


@dataclass(frozen=True)
class ProxyRange:
    """How much of the result rests on stand-in prices."""

    share: float                            # percent of product worth at proxy prices
    low: float                              # cash margin with every proxy at the low end of its range, $/bbl of crude
    high: float


def proxy_range(result: Result, t: Terms) -> ProxyRange:
    """Price the run with all proxies at one end of their range together. A bought feed moves with the product that it matches."""
    lines = {i: t.prices.line(i) for i in t.prices.rule}
    ranged = [i for i, x in lines.items() if x.kind == "proxy" and x.low is not None]
    ends = [worth(result, replace(t, prices=replace(t.prices, own={**t.prices.own, **{i: getattr(lines[i], end) for i in ranged}}))).per["cash_margin"] for end in ("low", "high")]
    now = worth(result, t)
    rests = sum(x.per_barrel for x in now.products if lines[x.id].kind == "proxy")
    return ProxyRange(100 * rests / now.per["product_worth"] if now.day["product_worth"] > 0 else 0.0, min(ends), max(ends))


def slate_error(repo: Repo, days: int = 1) -> float:
    """What the known gaps of the model against EIA are worth, in $/bbl of crude: the model's US products of 2025 less EIA's, at today's prices and after renewable fuel credits."""
    record = process.library().raw["blending"]["reference_check"]["us_2025_slate"]
    eia, model, prices = record["eia"]["values"], record["model"]["values"], Book("US", rules_for(repo, "US"), board(repo, days), {})
    credit = usual_credit(repo)
    left = lambda p: prices.usual(p) - (credit[0].value if credit and p in OWES_CREDITS else 0.0)
    value = lambda slate: sum(x / 100 * left(p if p in PRODUCTS else "GASOIL_SALES") for p, x in slate.items() if p in PRODUCTS or p == "UNFINISHED_KEROSENE_AND_LIGHT_OILS")
    return value(model) - value(eia)


# ---------------------------------------------------------------------------
# The whole answer
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Economics:
    """A plant with the user's changes next to the same plant as it usually runs."""

    plant: Plant
    settings: Settings
    edits: Edits
    cost: Mapping[str, Cost]
    usual_terms: Terms
    terms: Terms
    usual_run: Result                       # the latest regional utilization, the usual crude and every unit at work
    run: Result
    usual: Worth
    now: Worth

    @property
    def changed(self) -> bool:
        s = self.settings
        return self.edits.any or bool(s.crude or s.overrides or any(x < 1 for x in s.availability.values())) or abs(self.run.utilization - self.usual_run.utilization) > 1e-9

    @property
    def break_even(self) -> float:
        """The cost of crude at the refinery gate at which the cash margin is zero while the other prices stay."""
        return self.terms.prices.value(CRUDE) + self.terms.transport + self.now.per["cash_margin"]


def evaluate(repo: Repo, plant: Plant, settings: Settings = Settings(), edits: Edits = Edits()) -> Economics:
    """Run a plant and price the result, next to the same plant with its usual settings and prices."""
    _check(edits)
    base = process.usual_utilization(repo, plant)
    settings = settings if settings.utilization is not None else replace(settings, utilization=base)
    usual_run = process.rerun(plant, Settings(utilization=base))
    same = settings.utilization == base and not (settings.crude or settings.overrides or settings.availability)
    run = usual_run if same else process.rerun(plant, settings)
    usual_terms, now = terms(repo, plant, usual_run, Edits(days=edits.days)), terms(repo, plant, usual_run, edits, settings.crude)
    return Economics(plant, settings, edits, costs(repo, plant, edits), usual_terms, now, usual_run, run, worth(usual_run, usual_terms), worth(run, now))


def _check(edits: Edits) -> None:
    if not 1 <= edits.days <= pricing.TRADING_DAYS:
        raise ValueError("Choose between 1 and 252 trading days for the price average.")
    if edits.variable_pct is not None and not 0 <= edits.variable_pct <= 100:
        raise ValueError("The share of cost that moves with throughput must be between 0% and 100%.")
    if any(x is not None and not 0 <= x <= 100 for x in (edits.operating, edits.transport, edits.turnaround, edits.gas, edits.credits)):
        raise ValueError("A cost must be between 0 and 100 dollars.")
    if edits.power is not None and not 0 <= edits.power <= 200:
        raise ValueError("The price of power must be between 0 and 200 cents per kWh.")


def at_prices(prices: Board, own: bool = False) -> str:
    """How a sentence about money starts: the prices behind it, and whether the reader changed any figure."""
    when = prices.average or (f"prices of {pricing.day(prices.date)}" if prices.days == 1 else f"average prices of the {prices.days} trading days to {pricing.day(prices.date)}")
    return f"At {when}{' and with your own figures' if own else ''}"


def headline(e: Economics) -> str:
    """The result in three sentences."""
    p = e.now.per
    left = f"{money(p['cash_margin'])} is left" if p["cash_margin"] >= 0 else f"the plant loses {money(-p['cash_margin'])}"
    feeds = f" Other feeds cost {money(p['feeds'])}." if p["feeds"] >= 0.005 else ""
    owed = f" and {money(p['credits'])} of renewable fuel credits" if p["credits"] >= 0.005 else ""
    return (f"{at_prices(e.terms.prices.board, e.edits.any)}, the products are worth {money(p['product_worth'])} for each barrel of crude. Crude costs {money(p['crude'] + p['transport'])} at the refinery.{feeds} "
            f"After {money(p['variable_cost'] + p['fixed_cost'] - p['credits'])} of cash operating cost{owed}, {left}.")


# ---------------------------------------------------------------------------
# Against what owners earned
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MarginRow:
    """The model's margin of one refinery and year against the owner's, in $/bbl of crude and other feeds. After renewable fuel credits, before operating cost."""

    refinery_id: str
    owner: str
    year: int
    reported: float
    model: float

    @property
    def gap(self) -> float:
        return self.model - self.reported


@remembered(8)
def against_owners(repo: Repo) -> tuple[MarginRow, ...]:
    """Today's volumes at the prices of each past year, next to the margin that the owner published. Empty in a view without prices, or before the reports were out."""
    paid, rows = {c.first.year: c.value for c in credits(repo) if c.months == 12}, []
    for i, report in calibration.owner_reports(repo).items():
        if i not in process.sites(repo):
            continue
        try:
            e = evaluate(repo, Plant.from_refinery(repo, i))
        except LookupError:
            return ()
        rule, feed = e.usual_terms.prices.rule, total_feed(e.run)
        past, held = history(repo, e.run, e.usual_terms.prices), lambda item: 1.0 if item in OWES_CREDITS else rule[item].held
        margin = pd.Series(past.margin, index=pd.DatetimeIndex(past.months), dtype=float)
        owes = (sum(held(p) * x for p, x in e.run.products.items()) - sum(held(FEED + f) * x for f, x in e.run.purchased.items())) / feed          # the history holds the credits in all of its prices
        for y in report.years:
            own = margin[margin.index.year == y.year]
            if y.margin is not None and y.year in paid and len(own) == 12:
                rows.append(MarginRow(i, report.owner, y.year, y.margin, float(own.mean()) * e.run.balance.feed / feed - paid[y.year] * owes))
    return tuple(rows)


def owner_margin_text(repo: Repo) -> str | None:
    """How far the margin of a single refinery is off, in words, for every place that shows one."""
    rows = against_owners(repo)
    if not rows:
        return None
    gaps, years = [r.gap for r in rows], sorted({r.year for r in rows})
    side = "more" if np.mean(gaps) > 0 else "less"
    return (f"The owners of {calibration.count(len({r.refinery_id for r in rows}))} refineries publish the margin of each. For {process.listed([str(y) for y in years])}, the model gives these refineries ${abs(np.mean(gaps)):.2f} a barrel of feed {side} than the owners earned, on average. "
            f"The gaps run from {money(min(gaps))} to {money(max(gaps))}. One reason: the model sells at the prices of a trading hub, without the cost of the way there.")
