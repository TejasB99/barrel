"""What the morning brief watches, and how unusual each latest change is.

One rule ranks everything, so a small market can come before a big one:

1. Take the change over the latest week.
2. Compare it with the changes in the same weeks of the last five years, two weeks either side.
   The middle one is the *usual* change. The distance from it, in units of their usual spread,
   is the size of the surprise (a robust z-score). Where most of those weeks had exactly the same
   change, that spread is zero, and the average distance takes its place.
3. Count how many of the last 520 weeks had a surprise at least that large. That share is the
   rank, and it reads as "about 1 week in 14".

Step 3 matters because some lines are lumpier than others: the same z-score can be normal for
one series and rare for another.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.taxonomy import CORE_PRODUCTS, HUBS, PADDS, REGIONS, SUBPADDS, DataClass
from ..store.repo import Repo
from . import balances as B
from . import signal_features as F
from . import seasonality as S

SPEC = S.Spec()
#: Weeks that a change is ranked against: ten years.
WINDOW = 520
#: Below this many earlier weeks a rank means little, so the measure is left out.
MIN_WEEKS = 150
#: Turns an average distance into the spread of a normal distribution. 1.4826 does the same for the middle distance.
MEAN_TO_SIGMA = 1.2533
#: EIA's weekly exports before this week repeat an older monthly figure for up to nine weeks at a time.
#: They are carried forward, not measured, so they cannot say what a normal weekly change is.
EXPORTS_FROM = pd.Timestamp("2016-09-02")
#: "The largest since" is worth saying only when that was at least this long ago.
SINCE = pd.Timedelta(weeks=13)
#: Smallest surprise worth a line, by unit. Below this a change is real but does not matter to the market.
FLOORS = {"MMbbl": 0.14, "kb/d": 20.0, "%": 1.0, "$/bbl": 0.5, "$/gal": 0.02, "c/gal": 1.0, "points": 5.0}

WORDS = {
    "GASOLINE": "gasoline", "GASOLINE_FIN": "finished gasoline", "DISTILLATE": "distillate", "ULSD": "ULSD", "JET": "jet fuel", "CRUDE": "crude",
    "RESID": "residual fuel oil", "ETHANOL": "fuel ethanol", "TOTAL": "petroleum product",
}
THEMES: dict[str, str] = {
    "inventories": "Inventories", "refining": "Refining and production", "trade": "Imports and exports", "demand": "Implied demand",
    "movements": "Movements between regions", "tightness": "Market tightness", "prices": "Prices and spreads",
}
#: Each measure's theme and its heading in the watchlist.
MEASURES: dict[str, tuple[str, str]] = {
    "stocks": ("inventories", "Inventories"), "production": ("refining", "Production"), "utilization": ("refining", "Refinery utilization"), "runs": ("refining", "Refinery runs"),
    "imports": ("trade", "Imports"), "exports": ("trade", "Exports"), "demand": ("demand", "Implied demand"), "outflow": ("demand", "Implied net outflow"),
    "tightness": ("tightness", "Market tightness"),
    "price": ("prices", "Prices"), "spread": ("prices", "Price spreads"),
}


@dataclass(frozen=True)
class Subject:
    """One thing whose latest change can be news."""

    id: str                         # such as stocks.DISTILLATE.P1 or spread.ULSD_NYH_USGC
    measure: str
    product: str
    region: str                     # US, a PADD, a part of PADD 1, or CUSHING
    key: str | None                 # the published series, or None when it is calculated
    unit: str
    name: str                       # how to say it: "East Coast distillate stocks"
    ranked: bool = True             # False: available for the watchlist, but too close to another subject to rank

    @property
    def theme(self) -> str:
        return MEASURES[self.measure][0]

    @property
    def group(self) -> str:
        return MEASURES[self.measure][1]

    @property
    def plural(self) -> bool:
        return self.measure in {"stocks", "imports", "exports", "runs"}

    @property
    def is_price(self) -> bool:
        return self.measure in {"price", "spread"}

    @property
    def published_weekly(self) -> bool:
        return self.key is not None and self.key.startswith("W.")

    @property
    def data_class(self) -> DataClass:
        return DataClass.REPORTED if self.key else DataClass.DERIVED

    @property
    def floor(self) -> float:
        return FLOORS[self.unit]


def place(region: str) -> str:
    """A region used as an adjective: "East Coast"."""
    return (REGIONS.get(region) or HUBS[region]).short


def in_text(region: str) -> str:
    """A region used as a noun: "the East Coast"."""
    return place(region) if region in {"P1A", "CUSHING"} else f"the {place(region)}{' region' if region == 'P4' else ''}"


# ---------------------------------------------------------------------------
# The catalogue
# ---------------------------------------------------------------------------
def catalogue() -> dict[str, Subject]:
    """Everything a brief can report on or a watchlist can hold, by id. The public edition has no spot prices to follow."""
    return _catalogue(not get_settings().public)


def is_price(id: str) -> bool:
    """Whether a measure is a spot price or a spread. The public edition has none."""
    return id in _catalogue(True) and id not in _catalogue(False)


@lru_cache(maxsize=2)
def _catalogue(with_prices: bool) -> dict[str, Subject]:
    out: list[Subject] = []
    everywhere = ("US", *PADDS)

    def add(measure: str, product: str, regions: tuple[str, ...], component: str, what: str, *, series: str | None = None, unit: str = "kb/d", ranked: bool = True) -> None:
        for r in regions:
            out.append(Subject(f"{measure}.{product}.{r}", measure, product, r, f"W.{component}.{series or product}.{r}", unit, f"{place(r)} {what}", ranked))

    def stocks(product: str, regions: tuple[str, ...], ranked: bool = True) -> None:
        for r in regions:
            what = f"{'commercial ' if product == 'CRUDE' and r != 'CUSHING' else ''}{WORDS[product]} stocks"
            out.append(Subject(f"stocks.{product}.{r}", "stocks", product, r, B.inventory_key(product, r, "W"), "MMbbl", f"{place(r)} {what}", ranked))

    for p in ("GASOLINE", "DISTILLATE"):
        stocks(p, ("US", "P1", *SUBPADDS, *PADDS[1:]))
    stocks("JET", everywhere)
    stocks("CRUDE", (*everywhere, "CUSHING"))
    for p in ("GASOLINE", "DISTILLATE", "JET"):
        # EIA's headline weekly gasoline production and demand are for finished gasoline.
        series = "GASOLINE_FIN" if p == "GASOLINE" else p
        add("production", p, everywhere, "refinery_production", f"{WORDS[series]} production", series=series)
        add("imports", p, everywhere, "imports", f"{WORDS[p]} imports")
        add("exports", p, ("US",), "exports", f"{WORDS[p]} exports")
        add("demand", p, ("US",), "product_supplied", f"implied {WORDS[p]} demand", series=series)
    add("production", "CRUDE", ("US",), "field_production", "crude production")
    add("imports", "CRUDE", ("US",), "imports", "crude imports")
    add("imports", "CRUDE", PADDS, "commercial_imports", "crude imports")
    add("exports", "CRUDE", ("US",), "exports", "crude exports")
    add("utilization", "CRUDE", everywhere, "utilization", "refinery utilization", unit="%")
    # Smaller markets count at national level. Their regions are there for the watchlist.
    stocks("RESID", ("US",))
    stocks("ETHANOL", ("US",))
    add("production", "ETHANOL", ("US",), "biofuel_production", "fuel ethanol production")
    for measure, component in (("production", "refinery_production"), ("imports", "imports"), ("exports", "exports")):
        add(measure, "RESID", ("US",), component, f"{WORDS['RESID']} {measure}")
    add("demand", "RESID", ("US",), "product_supplied", f"implied {WORDS['RESID']} demand")
    # The same story told another way: runs move utilization, and ULSD is most of distillate.
    add("runs", "CRUDE", everywhere, "refinery_inputs", "refinery runs", ranked=False)
    add("demand", "TOTAL", ("US",), "product_supplied", "implied demand for all products", ranked=False)
    stocks("ULSD", ("US", "P1", *SUBPADDS, *PADDS[1:]), ranked=False)
    add("production", "ULSD", everywhere, "refinery_production", "ULSD production", ranked=False)
    add("imports", "ULSD", everywhere, "imports", "ULSD imports", ranked=False)
    stocks("RESID", ("P1", *SUBPADDS, *PADDS[1:]), ranked=False)
    stocks("ETHANOL", PADDS, ranked=False)
    out += _prices() if with_prices else []
    for p in CORE_PRODUCTS:
        for r in ("US", *PADDS, *(SUBPADDS if p in {"GASOLINE", "DISTILLATE"} else ())):
            out.append(Subject(f"tightness.{p}.{r}", "tightness", p, r, None, "points", f"{place(r)} {WORDS[p]} tightness score"))
    return {s.id: s for s in out}


#: Prices that can lead a line. The rest repeat them, such as the same crack on another crude.
_RANKED_PRICES = {
    "WTI", "BRENT", "WTI_BRENT", "ULSD_NYH_USGC", "GASOLINE_NYH_USGC", "DIESEL_LA_USGC", "GASOLINE_LA_USGC", "REGRADE_USGC", "HEATING_OIL_ULSD_NYH",
    "CRACK_GASOLINE_USGC_WTI", "CRACK_ULSD_USGC_WTI", "CRACK_JET_USGC_WTI",
}
_PRICE_REGION = {"New York Harbor": "P1", "US Gulf Coast": "P3", "Los Angeles": "P5", "Mont Belvieu, Texas": "P3"}


def _prices() -> list[Subject]:
    try:
        from . import pricing as P
    except ImportError:                                         # the brief works without prices and says so
        return []
    out = []
    for d in P.PRICES.values():
        product = d.product if d.product in WORDS else "TOTAL"
        out.append(Subject(f"price.{d.id}", "price", product, _PRICE_REGION.get(d.place, "US"), d.key, d.unit, f"{d.short} spot price", d.id in _RANKED_PRICES))
    for d in P.SPREADS.values():
        lead = P.PRICES[d.legs[0][0]]
        product = "CRUDE" if d.group == "crude" else lead.product if lead.product in WORDS else "TOTAL"
        name = d.name if d.group in {"crack", "margin"} else f"{d.name} spread" if "regrade" not in d.name.lower() else "Gulf Coast jet regrade"
        out.append(Subject(f"spread.{d.id}", "spread", product, _PRICE_REGION.get(lead.place, "US"), None, d.unit, name, d.id in _RANKED_PRICES))
    return out


# ---------------------------------------------------------------------------
# How unusual is the latest change?
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Reading:
    """The latest value of one subject, its change, and how that change compares with its own history."""

    subject: Subject
    date: pd.Timestamp
    value: float
    previous: float
    change: float
    usual: float                    # middle change in the same weeks of the last five years, two weeks either side
    average: float                  # five-year average change for the same week
    z: float                        # distance from usual, in units of the usual spread
    percent: float                  # percent of the weeks compared that were at least this unusual
    weeks: int                      # weeks compared
    since: pd.Timestamp | None      # last earlier week with a change at least this large in the same direction
    begins: pd.Timestamp            # first week with a change on record

    @property
    def surprise(self) -> float:
        return self.change - self.usual

    @property
    def matters(self) -> bool:
        return abs(self.surprise) >= self.subject.floor


@dataclass(frozen=True)
class Breadth:
    """How many measures moved unusually this week, against a normal week."""

    unusual: int                    # measures beyond nine weeks in ten of their own history
    measures: int
    typical: float                  # the same count in the middle week of the last ten years, scaled to today's measures
    busier_than: float              # percent of those weeks with a smaller share

    @property
    def kind(self) -> str:
        """The same in a word: "very quiet", "ordinary", "busy"."""
        p = self.busier_than
        return "very quiet" if p < 5 else "quiet" if p < 25 else "ordinary" if p <= 75 else "busy" if p <= 95 else "very busy"


def share_at_least(past: np.ndarray, now: float) -> tuple[float, int]:
    """(percent of ``past`` at least as large as ``now``, values compared). The latest value counts too, so this is never zero.

    Values are rounded first, so a tie stays a tie on every computer: see ``signal_features.percentile_of``.
    """
    past = np.round(past[~np.isnan(past)], 9)
    return 100.0 * (np.sum(past >= np.round(now, 9)) + 1) / (len(past) + 1), len(past)


def _score(panel: F.SeasonalPanel, stats: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """The size of every surprise, in units of the usual spread.

    That spread is the middle distance from the usual change, so it is zero where most of the comparable weeks had
    exactly the same change. EIA rounded US crude production to 100 kb/d for years, and some regions rarely import a
    fuel. Such a week still needs a score, or the fall of 1,000 kb/d in January 2024 would drop out of the brief.
    The average distance takes over there. If all of those weeks were the same, the average surprise of the whole
    window does. A measure that never moves gets no score.
    """
    z, usual = stats["z"].to_numpy(copy=True), stats["median"].to_numpy()
    surprise = panel.values - usual
    rows, columns = np.nonzero(np.isnan(z) & ~np.isnan(surprise))
    if len(rows):
        past = np.stack([panel._line[panel._rows[rows] - o, columns] for o in panel._pooled])
        near = np.nanmean(np.abs(past - usual[rows, columns]), axis=0)
        whole = np.nansum(np.abs(surprise), axis=0) / np.maximum(np.sum(~np.isnan(surprise), axis=0), 1)
        spread = MEAN_TO_SIGMA * np.where(near > 0, near, whole[columns])
        z[rows, columns] = np.where(spread > 0, surprise[rows, columns] / np.where(spread > 0, spread, 1.0), np.nan)
    return pd.DataFrame(z, index=stats["z"].index, columns=stats["z"].columns)


def read(values: pd.DataFrame, subjects: dict[str, Subject]) -> tuple[dict[str, Reading], pd.DataFrame]:
    """(latest reading for every column with enough history, all weekly surprises). ``values`` needs an unbroken weekly index."""
    if len(values) < 2:
        return {}, pd.DataFrame()
    change = values.diff()
    for c in values.columns:
        if subjects[c].measure == "exports":
            change.loc[:EXPORTS_FROM, c] = np.nan
    panel = F.SeasonalPanel(change, SPEC, start=values.index[max(len(values) - WINDOW - 1, 0)])
    stats, average = panel.robust(), panel.average().to_numpy()[-1]
    z, usual = _score(panel, stats), stats["median"].to_numpy()[-1]
    size, now, past = np.abs(z.to_numpy()), z.to_numpy()[-1], np.abs(z.to_numpy()[:-1])
    out: dict[str, Reading] = {}
    index, level, moves = values.index, values.to_numpy(dtype=float), change.to_numpy(dtype=float)
    for i, c in enumerate(values.columns):
        if np.isnan(now[i]):
            continue
        percent, weeks = share_at_least(past[:, i], size[-1, i])
        if weeks < MIN_WEEKS:
            continue
        moved, last = moves[:, i], moves[-1, i]
        as_large = np.flatnonzero(moved[:-1] >= last if last > 0 else moved[:-1] <= last) if last else ()
        out[c] = Reading(subject=subjects[c], date=index[-1], value=float(level[-1, i]), previous=float(level[-2, i]), change=float(last),
                         usual=float(usual[i]), average=float(average[i]), z=float(now[i]), percent=percent, weeks=weeks,
                         since=index[as_large[-1]] if len(as_large) else None, begins=index[np.flatnonzero(~np.isnan(moved))[0]])
    return out, z


def weekly_values(repo: Repo, subjects: list[Subject]) -> pd.DataFrame:
    """One column per subject on an unbroken weekly index. A week that EIA did not report stays missing."""
    index = F.weekly_index(repo)
    out = {}
    for s in subjects:
        values = repo.get(s.key, start=index[0])
        if len(values):
            out[s.id] = values.reindex(index)
    return pd.DataFrame(out, index=index)


def price_values(repo: Repo, subjects: list[Subject]) -> pd.DataFrame:
    """Prices one week apart, counted back from the latest published day. A holiday uses the last price before it."""
    from . import pricing as P

    last = repo.latest_period("D")
    index = pd.date_range(end=last, periods=(last - F.FIRST_WEEK).days // 7 + 1, freq="7D", name="period")
    out = {}
    for s in subjects:
        daily = P.daily(repo, s.id.split(".", 1)[1], s.unit)
        if len(daily):
            out[s.id] = daily.reindex(index, method="ffill", tolerance=pd.Timedelta(days=4))
    return pd.DataFrame(out, index=index)


def price_readings(repo: Repo, subjects: list[Subject], cat: dict[str, Subject]) -> dict[str, Reading]:
    """Like ``read``, for prices. A price moves every day, so its last move of this size can have ended on any day of the week."""
    from . import pricing as P

    out = read(price_values(repo, subjects), cat)[0]
    for i, r in out.items():
        if r.change and (r.since is None or r.date - r.since >= SINCE):         # nothing is said about a nearer one
            daily = P.daily(repo, i.split(".", 1)[1], r.subject.unit)
            before = daily.reindex(daily.index - pd.Timedelta(days=7), method="ffill", tolerance=pd.Timedelta(days=4)).to_numpy()
            moved = (daily - before)[daily.index < r.date]
            as_large = moved[(moved >= r.change - 1e-9) if r.change > 0 else (moved <= r.change + 1e-9)]
            out[i] = replace(r, since=as_large.index[-1] if len(as_large) else None)
    return out


def breadth(z: pd.DataFrame, ids: list[str]) -> Breadth | None:
    """Did more measures move unusually than in a normal week?"""
    size = z[[c for c in ids if c in z]].abs()
    size = size.loc[:, size.iloc[-1].notna() & (size.notna().sum() > MIN_WEEKS)]
    if size.shape[1] < 20 or len(size) < MIN_WEEKS:
        return None
    a = size.to_numpy()
    with np.errstate(invalid="ignore"):
        beyond = a > np.nanpercentile(a[:-1], 90, axis=0)
    share = beyond.sum(axis=1) / np.maximum((~np.isnan(a)).sum(axis=1), 1)
    past = share[:-1][(~np.isnan(a[:-1])).sum(axis=1) >= 0.5 * a.shape[1]]
    return Breadth(unusual=int(beyond[-1].sum()), measures=a.shape[1], typical=float(np.median(past) * a.shape[1]),
                   busier_than=float(100 * (np.mean(past < share[-1]) + 0.5 * np.mean(past == share[-1]))))


# ---------------------------------------------------------------------------
# Where does the latest level stand?
# ---------------------------------------------------------------------------
class Standings:
    """The latest level of every column against the same week of earlier years.

    The numbers match ``seasonality.snapshot``. Doing all columns at once is about fifty times faster.
    """

    def __init__(self, values: pd.DataFrame):
        last = values.index[-1]
        pooled, same = F.SeasonalPanel(values, SPEC, start=last), F.SeasonalPanel(values, replace(SPEC, pool=0), start=last)
        robust, edges = pooled.robust(), same.robust()
        slots = S._positions(values.index[-60:], "W")
        year_ago = values.iloc[-60:].to_numpy()[slots == slots[-1] - 52]
        now = values.iloc[-1]
        self.values = values
        self.table = pd.DataFrame({
            "value": now, "previous": values.iloc[-2], "change": now - values.iloc[-2], "change_4": now - values.iloc[-5],
            "yoy": now - (year_ago.mean(axis=0) if len(year_ago) else np.nan), "avg": pooled.average().iloc[-1], "min": edges["low"].iloc[-1], "max": edges["high"].iloc[-1],
            "percentile": pooled.percentile().iloc[-1], "robust_z": robust["z"].iloc[-1], "years": pd.Series(pooled.years[-1], index=values.columns),
        })
        self.table["deviation"] = self.table["value"] - self.table["avg"]
        self.table["deviation_pct"] = 100 * self.table["deviation"] / self.table["avg"].abs().where(lambda a: a > 1e-9)

    def of(self, subject_id: str) -> dict:
        """One column, in the shape of the API's ``Seasonal`` model without its unit."""
        row = {k: None if pd.isna(x) else float(x) for k, x in self.table.loc[subject_id].items()}
        return {**row, "years": int(row["years"] or 0), "streak": S.streak(self.values[subject_id].iloc[-120:].diff())}


def level_ranks(values: pd.DataFrame) -> dict[str, tuple[float, int, float]]:
    """How unusual each latest level is for the time of year: {column: (percent of weeks at least this far from normal, weeks, robust z)}."""
    z = F.SeasonalPanel(values, SPEC, start=values.index[max(len(values) - WINDOW - 1, 0)]).robust()["z"].to_numpy()
    out = {}
    for i, c in enumerate(values.columns):
        if not np.isnan(z[-1, i]):
            percent, weeks = share_at_least(np.abs(z[:-1, i]), abs(z[-1, i]))
            if weeks >= MIN_WEEKS:
                out[c] = percent, weeks, float(z[-1, i])
    return out
