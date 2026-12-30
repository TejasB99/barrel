"""Finds one line of data, such as East Coast distillate stocks, and gives its figures with references.

A track is either one published series or one line of a balance. The assistant takes weekly data
where EIA publishes it, and monthly data otherwise, and says which it used.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from ..analytics import balances as B
from ..analytics import seasonality as S
from ..analytics.lineage import balance_ref, series_ref
from ..api.schemas import line_from
from ..core.taxonomy import HUBS, PRODUCTS, REFINING_DISTRICTS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import links
from .answer import AssistantLineChart, AssistantSeasonalChart, AssistantSource, AssistantWorking, CannotAnswer, Shown, Writer, market_text, place_text, product_text, region_text, work_out


@dataclass(frozen=True)
class Measure:
    id: str
    noun: str                       # as it stands after the market: "stocks"
    plural: bool = True
    rows: tuple[str, ...] = ()      # balance lines that hold it, in order of preference
    unit: str = "kb/d"
    level: bool = False             # a level at a point in time, not a rate


MEASURES: dict[str, Measure] = {m.id: m for m in (
    Measure("stocks", "stocks", unit="MMbbl", level=True),
    Measure("production", "production", False, ("refinery_production", "biofuel_production", "field_production")),
    Measure("field_production", "field production", False, ("field_production",)),
    Measure("demand", "implied demand", False, ("product_supplied",)),
    Measure("imports", "imports", True, ("imports", "commercial_imports")),
    Measure("exports", "exports", True, ("exports",)),
    Measure("net_receipts", "net receipts from other regions", True, ("net_receipts",)),
    Measure("receipts", "gross receipts from other regions"),
    Measure("shipments", "gross shipments to other regions"),
    Measure("supply", "total supply", False, ("total_supply",)),
    Measure("stock_change", "net stock change", False, ("stock_change",)),
    Measure("runs", "refinery runs", True, ("refinery_inputs",)),
    Measure("utilization", "refinery utilization", False, unit="%", level=True),
    Measure("capacity", "operable refining capacity", False, level=True),
    Measure("days_supply", "days of supply", True, ("days_supply",), "days", True),
    Measure("yield", "refinery yield", False, unit="%", level=True),
    Measure("spr", "Strategic Petroleum Reserve stocks", unit="MMbbl", level=True),
    Measure("ethanol_blended", "ethanol blended in", False, ("ethanol_blended",)),
    Measure("retail", "retail price", False, unit="$/gal", level=True),
)}
#: Measures of refineries as a whole. The product in the question does not change them.
OF_REFINERIES = {"runs", "utilization", "capacity", "spr", "field_production"}
_YIELD_OF = {"GASOLINE": "GASOLINE_FIN", "ULSD": "DISTILLATE"}
_BETWEEN_REGIONS = {"net_receipts", "receipts", "shipments"}
#: EIA surveys pump prices for these two fuels.
_RETAIL = {**dict.fromkeys(("GASOLINE", "GASOLINE_FIN", "GASOLINE_CONV", "GASOLINE_RFG"), "GASOLINE"), **dict.fromkeys(("DISTILLATE", "ULSD"), "ULSD")}
_RETAIL_SERIES = {"GASOLINE": "RETAIL_REGULAR", "ULSD": "RETAIL_DIESEL"}


@dataclass
class Track:
    product: str
    region: str
    measure: str
    freq: str
    name: str
    unit: str
    cls: DataClass
    values: pd.Series
    key: str | None = None
    balance: B.Balance | None = None
    row: str | None = None
    notes: list[str] = field(default_factory=list)      # why this line and not another
    _stats: dict = field(default_factory=dict, repr=False)

    @property
    def plural(self) -> bool:
        return MEASURES[self.measure].plural

    @property
    def was(self) -> str:
        return "were" if self.plural else "was"

    @property
    def title(self) -> str:
        """The name at the top of a chart or in a row of a table."""
        name = self.name.removeprefix("the ")
        return name[0].upper() + name[1:]

    @property
    def last(self) -> pd.Timestamp:
        return self.values.index[-1]

    def on(self, at: Any = None) -> pd.Timestamp:
        """The latest period on or before a date."""
        index = self.values.index if at is None else self.values.index[self.values.index <= pd.Timestamp(at)]
        if not len(index):
            raise CannotAnswer(f"EIA has no figure for {self.name} on or before {pd.Timestamp(at):%B %Y}. The first is for {self.values.index[0]:%B %Y}.")
        return index[-1]

    def stats(self, at: pd.Timestamp) -> dict:
        if at not in self._stats:
            self._stats[at] = S.snapshot(self.values, self.freq, at) if self.key else B.summarise(self.balance, at)[self.row]
        return self._stats[at]

    def figure(self, w: Writer, what: str = "value", at: pd.Timestamp | None = None) -> Shown:
        """One number: value, previous, change, change_4, yoy, avg, deviation, deviation_pct, min, max or percentile."""
        at = at if at is not None else self.last
        return self._published(w, what, at) if self.key else self._line(w, what, at)

    def _published(self, w: Writer, what: str, at: pd.Timestamp) -> Shown:
        if what == "value":
            return w.figure(self.name, self.values.get(at), self.unit, DataClass.REPORTED, period=at, freq=self.freq, ref=series_ref(self.key, at), digits=self._digits(self.unit))
        unit = {"deviation_pct": "%", "percentile": "percentile"}.get(what, self._change_unit(what))
        if made := self._made_of(w, what, at):
            return w.figure(f"{self.name}, {_WORDS[what]}", self.stats(at).get(what), unit, DataClass.DERIVED, period=at, freq=self.freq, working=made, digits=None if what == "deviation_pct" else self._digits(unit))
        source = AssistantSource(path=links.api(w.repo, "/seasonal", key=self.key, at=at), field=f"stats.{what}")
        return w.figure(f"{self.name}, {_WORDS[what]}", self.stats(at).get(what), unit, DataClass.DERIVED, period=at, freq=self.freq, source=source, digits=None if what == "deviation_pct" else self._digits(unit))

    def _made_of(self, w: Writer, what: str, at: pd.Timestamp) -> AssistantWorking | None:
        """The two figures behind a change or a comparison, so that a click shows both. None if one of them is an average of several weeks."""
        now = self.values.get(at)
        if what in {"deviation", "deviation_pct"}:
            avg = self._published(w, "avg", at)
            rule, text = ("difference", "This figure minus its average for the same time of year over the last five years") if what == "deviation" else ("percent_change", "This figure against its average for the same time of year over the last five years")
            same = avg.value and now is not None and abs((work_out(rule, [now, avg.value]) or 0.0) - (self.stats(at).get(what) or 0.0)) < 1e-6       # type: ignore[arg-type]
            return AssistantWorking(rule=rule, text=text, of=[self._published(w, "value", at).figure.id, avg.figure.id]) if same else None                      # type: ignore[arg-type]
        steps = {"change": 1, "change_4": 1 if self.freq == "M" else 4, "yoy": 12 if self.freq == "M" else 52}.get(what)
        if steps is None or now is None:
            return None
        before = self.values.index[self.values.index < at]
        found = [p for p in before[-steps - 2:] if abs((at - p).days - {"M": 30.44, "W": 7}[self.freq] * steps) < 20] if what == "yoy" else list(before[-steps:][:1]) if len(before) >= steps else []
        found = [p for p in found if abs((now - self.values[p]) - (self.stats(at).get(what) or 0.0)) < 1e-9]                # EIA's weeks shift by one over the years. Only a week that gives the same change counts
        if len(found) != 1:
            return None
        then = found[0]
        text = {"change": f"This figure minus the one of the {'week' if self.freq == 'W' else 'month'} before", "change_4": "This figure minus the one of four weeks before" if self.freq == "W" else "This figure minus the one of the month before", "yoy": "This figure minus the one of a year before"}[what]
        return AssistantWorking(rule="difference", text=text, of=[series_ref(self.key, at), series_ref(self.key, then)], values=[float(now), float(self.values[then])])

    def _line(self, w: Writer, what: str, at: pd.Timestamp) -> Shown:
        column = {"value": "current", "deviation": "vs_avg"}.get(what, what)
        if what == "deviation_pct":
            return w.work(f"{self.name}, {_WORDS[what]}", "percent_change", [self.figure(w, "value", at), self.figure(w, "avg", at)], "%", "This period against the five-year average")
        value = self.stats(at).get(column)
        label = self.name if what == "value" else f"{self.name}, {_WORDS[what]}"
        return w.figure(label, value, self._change_unit(what), self.cls if what == "value" else DataClass.DERIVED, period=at, freq=self.freq,
                        ref=balance_ref(self.balance, self.row, at, None if what == "value" else column))

    def _digits(self, unit: str) -> int | None:
        """EIA gives refinery utilization and yields to a tenth of a point, and the tenths matter: 97.8% is not 98%."""
        return 1 if unit == self.unit == "%" else None

    def _change_unit(self, what: str) -> str:
        return "points" if self.unit == "%" and what in {"change", "change_4", "yoy", "deviation"} else self.unit

    def has(self, what: str, at: pd.Timestamp) -> bool:
        stats = self.stats(at)
        return stats.get({"value": "current", "deviation": "vs_avg"}.get(what, what) if not self.key else what) is not None or (what == "deviation_pct" and not self.key and bool(stats.get("avg")))

    def line_chart(self, w: Writer, part: pd.Series, note: str | None = None) -> AssistantLineChart:
        """A stretch of the line, with the address that gives the same values."""
        first, last = part.index[0], part.index[-1]
        path = links.api(w.repo, "/series", keys=self.key, start=first, end=last) if self.key else links.api(w.repo, "/balance", product=self.product, region=self.region, freq=self.freq, at=last, periods=min(len(part), 520))
        return AssistantLineChart(title=self.title, unit=self.unit, lines=[line_from(part, "line", self.title, self.unit, self.cls, key=self.key)], source=AssistantSource(path=path), note=note)

    def seasonal_chart(self, w: Writer, at: pd.Timestamp) -> AssistantSeasonalChart:
        c = S.seasonal_chart(self.values, self.freq, at)
        c.pop("years")
        path = links.api(w.repo, "/seasonal", key=self.key, at=at) if self.key else links.api(w.repo, "/balance", product=self.product, region=self.region, freq=self.freq, at=at, periods=132 if self.freq == "M" else 520)
        return AssistantSeasonalChart(title=self.title, unit=self.unit, freq=self.freq, source=AssistantSource(path=path), **c)


_WORDS = {"previous": "previous period", "change": "change on the period", "change_4": "change over four weeks", "year_ago": "a year earlier", "yoy": "change on the year", "avg": "five-year average",
          "deviation": "against the five-year average", "deviation_pct": "percent from the five-year average", "min": "five-year low", "max": "five-year high", "percentile": "percentile"}


def name_of(product: str, region: str, measure: str) -> str:
    noun = MEASURES[measure].noun
    if measure == "spr":
        return noun
    if measure == "retail":
        return f"the {region_text(region)} retail price of {'diesel' if product == 'ULSD' else 'regular gasoline'}"
    if measure == "ethanol_blended":
        return f"ethanol blended into {region_text(region)} {product_text(product)}"
    if measure in {"utilization", "capacity"}:
        return f"{region_text(region)} {noun}"
    if measure == "runs":
        return f"{region_text(region)} crude runs" if product == "CRUDE" else f"{region_text(region)} refinery use of {product_text(product)}"
    if measure == "field_production" or (measure == "production" and product == "CRUDE"):
        return f"{region_text(region)} crude production"
    return f"{market_text(product, region)} {noun}" if measure != "days_supply" else f"{region_text(region)} days of supply of {product_text(product)}"


def find(repo: Repo, product: str, region: str, measure: str, freq: str | None = None) -> Track:
    """The best line for a market and a measure. Raises ``CannotAnswer`` with the reason when EIA publishes none."""
    notes: list[str] = []
    if measure in OF_REFINERIES:
        product = "CRUDE"
    if measure == "demand" and product == "CRUDE":
        measure = "runs"
        notes.append("Refineries are the users of crude, so this shows crude runs.")
    if measure == "spr":
        region = "US"
    if measure == "retail":
        if product not in _RETAIL:
            raise CannotAnswer("EIA publishes pump prices for gasoline and diesel only.", ["What is the US retail gasoline price?"])
        product = _RETAIL[product]
    if region in SUBPADDS and measure not in {"stocks", "retail"}:
        parent = REGIONS[region].parent
        notes.append(f"EIA publishes stocks but no balance for {place_text(region)}, so this uses {place_text(parent)}.")
        region = parent
    if region in HUBS and measure != "stocks":
        raise CannotAnswer(f"EIA publishes only crude inventories for {HUBS[region].name}.", [f"What are {HUBS[region].short} crude stocks?"])
    if region == "US" and measure in _BETWEEN_REGIONS:
        raise CannotAnswer("Movements between regions cancel out for the country as a whole, so there is no US figure.", ["Which region is most dependent on domestic receipts?"])
    for f in ([freq] if freq else ["W", "M"]):
        track = _find(repo, product, region, measure, f)
        if track is not None:
            if f == "M" and freq is None and _weekly_somewhere(measure, product):
                notes.append(f"EIA publishes weekly {MEASURES[measure].noun} for the whole country only, so this is the monthly figure.")
            track.notes = notes + track.notes
            return track
    if freq == "W":                                 # a week was asked for, but only months exist
        return find(repo, product, region, measure, None)
    if any(without_stocks(repo, product, region, f) for f in "WM"):
        raise no_balance(product, region)
    raise CannotAnswer(f"EIA does not publish {name_of(product, region, measure)}." if region != "US" or product != "TOTAL" else "EIA does not publish that total.",
                       _nearest(product, region, measure))


def no_balance(product: str, region: str) -> CannotAnswer:
    return CannotAnswer(f"EIA publishes no {market_text(product, region)} stocks, so BARREL has no balance for that market.", _nearest(product, region, "stocks"))


def _nearest(product: str, region: str, measure: str) -> list[str]:
    """The stocks of the same market, or of the larger region when it is the stocks that nobody publishes."""
    if product not in PRODUCTS or region not in REGIONS:
        return []
    there = region if measure != "stocks" else REGIONS[region].parent
    return [f"What are {market_text(product, there)} stocks?"] if there else []


def _weekly_somewhere(measure: str, product: str) -> bool:
    return measure in {"demand", "exports"} and B.supported(product, "US", "W")


def without_stocks(repo: Repo, product: str, region: str, freq: str) -> bool:
    """A balance starts from the stocks, so a market whose stocks EIA does not publish has none, such as reformulated gasoline in the Rocky Mountains."""
    return product in PRODUCTS and region in REGIONS and B.supported(product, region, freq) and B.stock_series(repo, product, region, freq).empty


def _find(repo: Repo, product: str, region: str, measure: str, freq: str) -> Track | None:
    m, name = MEASURES[measure], name_of(product, region, measure)
    key = {
        "stocks": f"{freq}.stocks_{'commercial' if product == 'CRUDE' and (region not in HUBS or freq == 'W') else 'end'}.{product}.{region}",
        "spr": f"{freq}.stocks_spr.CRUDE.US", "utilization": f"{freq}.utilization.CRUDE.{region}", "capacity": f"{freq}.capacity_operable.CRUDE.{region}",
        "yield": f"M.yield_pct.{_YIELD_OF.get(product, product)}.{region}" if freq == "M" else "",
        "retail": f"{freq}.price_retail.{_RETAIL_SERIES.get(product, product)}.{region}", "days_supply": f"{freq}.days_supply.{product}.{region}", "receipts": f"{freq}.receipts.{product}.{region}", "shipments": f"{freq}.shipments.{product}.{region}",
    }.get(measure)
    if key and repo.has(key):
        s = repo.get(key)
        if len(s):
            info = repo.info(key)
            note = ["Crude stocks here are commercial stocks. They leave out the Strategic Petroleum Reserve."] if measure == "stocks" and product == "CRUDE" and region not in HUBS else []
            return Track(product, region, measure, freq, name, info.unit, DataClass.REPORTED, s, key=key, notes=note)
    if region in REFINING_DISTRICTS or region in HUBS or not m.rows or not B.supported(product, region, freq) or without_stocks(repo, product, region, freq):
        return None
    b = B.get_balance(repo, product, region, freq)
    for row in m.rows:
        if row in b.values and b.values[row].notna().any():
            note = [b.row(row).note] if measure == "production" and product == "GASOLINE" else []
            return Track(product, region, measure, freq, name, b.unit(row), b.row(row).data_class, b.values[row].dropna(), balance=b, row=row, notes=note)
    return None
