"""What the data says about the numbers a scenario needs, so that nobody has to guess them.

* **Yields**: how much of each fuel a barrel of crude makes, from EIA's regional reports.
* **Refineries**: the crude capacity of one plant.
* **Unit outages**: what a plant loses when units stop, from BARREL's process model.
* **Cold**: how much heating demand one colder degree adds, measured on past winters.
* **Storms**: how much Gulf Coast refining stopped after past hurricanes.
* **Shared losses**: how much of a past loss came out of Gulf Coast tanks, and how much its buyers took.
* **Pace**: how much of a loss extra supply makes up within a month.
* **Tight markets abroad**: what the flows did in 2022, when they did not help.

Every function reads through the ``Repo``, so a run for a past date uses only what was
public then. A function that has no data says so. It never returns a stand-in number.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..analytics.lineage import series_ref
from ..analytics.seasonality import PANDEMIC
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, find_region
from ..store.repo import Repo
from .baseline import MIN_YEARS, YEARS, _mean, _Months, once, project

YIELD_YEARS = 3
YIELD_OF = {"GASOLINE": "GASOLINE_FIN", "DISTILLATE": "DISTILLATE", "JET": "JET"}

#: First and last landfall on the US Gulf Coast of storms that closed refineries. Storms less than
#: four weeks apart count as one episode, because the second hit plants that were still down.
#: Source: NOAA National Hurricane Center, Atlantic hurricane database (HURDAT2),
#: https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt, retrieved 2026-12-29.
STORMS = {
    "Katrina and Rita": ("2005-08-29", "2005-09-24"), "Gustav and Ike": ("2008-09-01", "2008-09-13"), "Isaac": ("2012-08-29", "2012-08-29"),
    "Harvey": ("2017-08-25", "2017-08-25"), "Laura": ("2020-08-27", "2020-08-27"), "Ida": ("2021-08-29", "2021-08-29"),
}

#: Process units by their id in ``data/reference/refining_process.json``, with the names that the refinery screens use.
UNIT_NAMES = {
    "FCC": "catalytic cracker", "HCU": "hydrocracker", "COKER": "coker", "REFORMER": "reformer", "ALKY": "alkylation unit", "VDU": "vacuum unit", "CDU": "crude unit",
    "ISOM": "isomerization unit", "HDT_DIESEL": "diesel hydrotreater", "HDT_KERO": "kerosene hydrotreater", "HDT_NAPHTHA": "naphtha hydrotreater", "HDT_GASOIL": "gasoil hydrotreater",
}
#: Other names that a user may type for them.
_ALIASES = {"CATCRACKER": "FCC", "CATALYTICCRACKER": "FCC", "HYDROCRACKER": "HCU", "HYDROCRACKING": "HCU", "COKING": "COKER", "ALKYLATION": "ALKY", "REFORMING": "REFORMER", "VACUUM": "VDU",
            "DIESELHYDROTREATER": "HDT_DIESEL", "JETFUELHYDROTREATER": "HDT_KERO", "CRACKERFEEDHYDROTREATER": "HDT_GASOIL"}


# ---------------------------------------------------------------------------
# Yields
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Yield:
    mean: float                     # barrels from 100 barrels of crude and unfinished oils
    low: float
    high: float
    refs: tuple[str, ...]


@dataclass(frozen=True)
class Yields:
    area: str
    period: str                     # "January 2024, 2025 and 2026"
    fuels: dict[str, Yield]
    slate: dict[str, float]         # every product EIA reports, plus PROCESSING_GAIN, which is negative. Adds up to 100 before rounding


def plain_date(d: date | pd.Timestamp, year: bool = True) -> str:
    """A date in words: "14 January 2027"."""
    return f"{d.day} {d:%B %Y}" if year else f"{d.day} {d:%B}"


def yields(repo: Repo, area: str, first: pd.Timestamp, last: pd.Timestamp) -> Yields:
    """EIA's reported yields for the calendar months from ``first`` to ``last``, averaged over the latest three years."""
    months = tuple(dict.fromkeys(d.month for d in pd.date_range(first, last + pd.offsets.MonthEnd(0), freq="ME"))) or (first.month,)
    return once(repo, "yields", (area, months), lambda: _yields(repo, area, months), keep=128)


def _yields(repo: Repo, area: str, months: tuple[int, ...]) -> Yields:
    def pick(product: str, where: str) -> pd.Series:
        s = repo.series("M", "yield_pct", product, where)
        return pd.concat([s[s.index.month == m].tail(YIELD_YEARS) for m in months]).sort_index() if len(s) else s

    region = find_region(area)
    fuels, periods = {}, None
    for product, key in YIELD_OF.items():
        where = region.parent if region.level == "district" and len(pick(key, area)) < YIELD_YEARS else area
        s = pick(key, where)
        if s.empty:
            raise LookupError(f"EIA reports no refinery yields for {region.name} at this date, so BARREL cannot turn a refinery loss into products.")
        fuels[product] = Yield(float(s.mean()), float(s.min()), float(s.max()), tuple(series_ref(f"M.yield_pct.{key}.{where}", d) for d in s.index))
        periods = s.index if periods is None else periods
    slate = {}
    for product in [i.product for i in repo.find(freq="M", component="yield_pct", region=area)]:
        s = pick(product, area).reindex(periods)
        if s.notna().any():
            slate[product] = float(s.fillna(0.0).mean())            # EIA leaves a line out in months when it is zero
    return Yields(area, _months_in_words(periods), fuels, slate)


def _months_in_words(periods: pd.DatetimeIndex) -> str:
    by_year = {y: tuple(periods[periods.year == y].month) for y in periods.year.unique()}
    if len(set(by_year.values())) == 1:
        months = list(dict.fromkeys(f"{d:%B}" for d in periods))
        span = months[0] if len(months) == 1 else f"{months[0]} to {months[-1]}"
        years = [str(y) for y in by_year]
        return f"{span} {years[0]}" if len(years) == 1 else f"{span} in {', '.join(years[:-1])} and {years[-1]}" if len(months) > 1 else f"{span} {', '.join(years[:-1])} and {years[-1]}"
    return f"the same calendar months between {periods[0]:%B %Y} and {periods[-1]:%B %Y}"


# ---------------------------------------------------------------------------
# Refineries
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Plant:
    id: str
    name: str
    region: str
    district: str                   # refining district, whose yields are closer to the plant's own than the region's
    capacity_kbd: float
    source: str


def refinery_table(repo: Repo) -> pd.DataFrame | None:
    """The refinery list, or None if this dataset has none or it was not public yet."""
    def read() -> pd.DataFrame | None:
        try:
            table = repo.table("refineries")
        except (KeyError, OSError):
            return None
        if repo.as_of is not None:
            table = table[pd.to_datetime(table["released"]) <= pd.Timestamp(repo.as_of).tz_localize(None)]
        return table.set_index("refinery_id") if len(table) else None

    return once(repo, "refineries", (), read)


def refinery(repo: Repo, refinery_id: str) -> Plant:
    table = refinery_table(repo)
    if table is None:
        raise LookupError("This dataset has no refinery list for this date. Enter a crude capacity instead of choosing a refinery.")
    if refinery_id not in table.index:
        raise LookupError("BARREL has no refinery with this id. Choose one from the list, or enter a crude capacity.")
    row = table.loc[refinery_id]
    if not row["cdu_operable_bcd"] > 0:
        raise LookupError(f"EIA reports no crude capacity for {row['name']}, so an outage there cannot be measured in crude runs.")
    if refinery_id in (gone := closed_since(repo)):
        raise LookupError(f"{row['name']} has been shut since {gone[refinery_id]}, so it has no crude runs to lose. Choose another refinery, or enter a crude capacity.")
    if row.get("cdu_idle_bcd", 0.0) >= row["cdu_operable_bcd"]:
        raise LookupError(f"EIA lists {row['name']} as idle on {plain_date(row['capacity_date'])}, so it has no crude runs to lose. To test a plant of its size, enter a crude capacity instead.")
    return Plant(refinery_id, str(row["name"]), str(row["padd"]), str(row["district"]), float(row["cdu_operable_bcd"]) / 1000.0,
                 f"EIA Refinery Capacity Report: operable crude capacity on {plain_date(row['capacity_date'])}, in barrels per calendar day.")


def closed_since(repo: Repo) -> dict[str, str]:
    """Plants that closed after EIA's list and before the date of this view, with the month. The process model keeps the record, but an outage of a whole plant must also work without it."""
    try:
        from ..refining import process

        found = getattr(process, "closures", lambda _: {})(repo)
    except (ImportError, OSError):
        return {}
    return {id: f"{pd.Timestamp(change['date']):%B %Y}" for id, change in found.items()}


# ---------------------------------------------------------------------------
# Units out of service
# ---------------------------------------------------------------------------
NO_MODEL = "BARREL's refinery process model is not installed, so it cannot work out a unit outage. Use a refinery outage instead."


def unit_id(name: str) -> str:
    """The standard id for a unit, however the user wrote it. The names that BARREL shows count as well."""
    plain = lambda text: re.sub(r"[^A-Z0-9]", "", text.upper())
    known = {**_ALIASES, **{plain(text): id for id, shown in UNIT_NAMES.items() for text in (id, shown)}}
    return known.get(plain(name)) or name.strip().upper()


def has_process_model() -> bool:
    from importlib.util import find_spec

    try:
        return find_spec("barrel.refining.process") is not None
    except (ImportError, ValueError):
        return False


def units_out(repo: Repo, *, region: str, refinery_id: str | None, availability: dict[str, float], utilization: float, capacity_kbd: float | None, crude: str | None) -> dict[str, float]:
    """Change in kb/d of every product, and of crude runs as ``CRUDE``, when units run at these shares of their capacity. From the refinery process model.

    With ``capacity_kbd`` and no refinery, the result describes a plant of that size with the
    region's average mix of units.
    """
    try:
        from ..refining import process
    except ImportError as exc:
        raise LookupError(NO_MODEL) from exc
    plant = process.Plant.from_refinery(repo, refinery_id) if refinery_id else process.Plant.from_region(repo, region)

    def settings(units: dict[str, float]) -> Any:
        given = {"utilization": utilization, "availability": units, "overrides": {}}
        if crude:
            return process.Settings(**given, crude=crude)
        try:
            return process.Settings(**given)
        except TypeError:                   # the model has no default crude
            return process.Settings(**given, crude="medium_sour")

    run = getattr(process, "rerun", process.run)        # with a memory: the plant with every unit at work is asked for again and again
    normal, down = run(plant, settings({})), run(plant, settings(availability))
    before, after = _products(normal), _products(down)
    feed = float(_part(normal.balance, "feed"))
    scale = 1.0 if refinery_id or not capacity_kbd else capacity_kbd * utilization / feed if feed > 0 else 0.0
    change = {p: (after.get(p, 0.0) - before.get(p, 0.0)) * scale for p in {**before, **after}}
    return {**change, "CRUDE": (float(_part(down.balance, "feed")) - feed) * scale}


def later_list(repo: Repo) -> str | None:
    """In a view from before EIA's refinery list came out, a sentence that says so. BARREL has no earlier edition."""
    if repo.as_of is None:
        return None
    try:
        table = repo.table("refineries")
    except (KeyError, OSError):
        return None
    released = pd.Timestamp(table["released"].max())
    if released <= pd.Timestamp(repo.as_of).tz_localize(None):
        return None
    return f"The mix of units comes from EIA's list of {plain_date(table['capacity_date'].max())}. EIA published it on {plain_date(released)}, after the date of this view. BARREL has no earlier edition."


def _products(result: Any) -> dict[str, float]:
    return {k: float(v) for k, v in dict(result.products).items()}


def _part(thing: Any, name: str) -> float:
    return thing[name] if isinstance(thing, dict) else getattr(thing, name)


# ---------------------------------------------------------------------------
# Cold weather
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Sensitivity:
    slope: float                    # kb/d of demand for each extra heating degree day a day
    error: float                    # standard error
    basis: str


def cold_sensitivity(repo: Repo, region: str, product: str) -> Sensitivity | None:
    """How much implied demand rises with each degree of extra cold, or None if the weather table is missing."""
    return once(repo, "cold", (region, product), lambda: _cold(repo, region, product))


def _cold(repo: Repo, region: str, product: str) -> Sensitivity | None:
    """Regress monthly implied demand on colder-than-normal degree days in winter months since 2010.

    Month and winter dummies take out the season and the trend, so the slope compares a cold
    January with a mild January of about the same time. The error allows for uneven variance (HC1).
    """
    days = _degree_days(repo)
    if days is None:
        return None
    d = days[days["region"] == region].set_index("period")
    monthly = (d["hdd"] - d["hdd_normal"]).resample("ME").agg(["mean", "count"])
    extra = monthly["mean"][monthly["count"] == monthly.index.days_in_month]                    # whole months only
    demand = B.get_balance(repo, product, region, "M").values["product_supplied"]
    z = pd.concat([demand.rename("demand"), extra.rename("extra")], axis=1).dropna()
    z = z[(z.index >= "2010-01-01") & z.index.month.isin([11, 12, 1, 2, 3]) & ~((z.index >= PANDEMIC[0].replace(day=1)) & (z.index <= PANDEMIC[1]))]
    if len(z) < 30:
        return None
    winter = z.index.year + (z.index.month >= 7)
    dummies = [(z.index.month == m).astype(float) for m in (12, 1, 2, 3)] + [(winter == y).astype(float) for y in sorted(set(winter))[1:]]
    x = np.column_stack([z["extra"], np.ones(len(z)), *dummies])
    y = z["demand"].to_numpy()
    bread = np.linalg.pinv(x.T @ x)
    beta = bread @ x.T @ y
    rest = y - x @ beta
    n, k = x.shape
    cov = bread @ (x.T * rest**2 @ x) @ bread * n / (n - k)
    return Sensitivity(float(beta[0]), float(np.sqrt(cov[0, 0])),
                       f"Measured on {n} winter months from {z.index[0]:%B %Y} to {z.index[-1]:%B %Y}, with month and winter effects removed (standard error {np.sqrt(cov[0, 0]):.1f}). "
                       "The data is monthly, so a short cold spell could act faster or slower than this. Sources: EIA implied demand and NOAA population-weighted degree days.")


def _degree_days(repo: Repo) -> pd.DataFrame | None:
    def read() -> pd.DataFrame | None:
        try:
            t = repo.table("degree_days", freq=["D"], basis=["observed"])
        except (KeyError, OSError):
            return None
        if repo.as_of is None:
            return t if len(t) else None                # the dataset keeps these rows for everybody, so this is not another copy
        t = t[pd.to_datetime(t["known_at"], utc=True) <= pd.Timestamp(repo.as_of).tz_convert("UTC")]
        return t[["region", "period", "hdd", "hdd_normal"]] if len(t) else None

    return once(repo, "degree days", (), read, keep=1)


# ---------------------------------------------------------------------------
# Hurricanes
# ---------------------------------------------------------------------------
STORM_WEEKS = 8
APART = 70                          # days between a storm and a week that can still show what is usual


@dataclass(frozen=True)
class Storms:
    worst: dict[str, float]         # episode -> largest weekly fall in Gulf Coast crude runs, % of what is usual for the week
    lost: dict[str, float]          # episode -> crude not run in the eight weeks from the first landfall, against the usual, MMbbl
    low: float
    high: float
    sentence: str


def storm_history(repo: Repo) -> Storms | None:
    """How far Gulf Coast crude runs fell in each past storm, or None if fewer than three can be seen.

    Runs fall every autumn, because plants stop for maintenance, and the baseline holds that fall already. So a week
    counts against the four weeks before the storm, moved by the usual change of the season. Without this, the
    maintenance after Ida or Laura would pass for storm damage.
    """
    def measure() -> Storms | None:
        runs, worst, lost = repo.get("W.refinery_inputs.CRUDE.P3"), {}, {}
        for name, (first, last) in STORMS.items():
            before, after = runs[runs.index < first].tail(4), runs[runs.index >= last].head(4)
            if len(before) == 4 and len(after) == 4:
                gap, usual = runs_against_usual(runs, pd.Timestamp(first))
                until = len(runs[first : after.index[-1]])                      # the weeks from the first landfall to the fourth after the last one
                worst[name] = float(100 * max((gap / usual)[:until].max(), 0.0))
                lost[name] = float(gap.clip(min=0).sum() * 7 / 1000)
        if len(worst) < 3:
            return None
        big = max(worst, key=worst.get)
        return Storms(worst, lost, min(worst.values()), worst[big],
                      f"In {len(worst)} past storm episodes, Gulf Coast crude runs fell by {min(worst.values()):.0f}% to {worst[big]:.0f}% against the usual for the season in the worst week. The largest fall followed {big} in {STORMS[big][0][:4]}.")

    return once(repo, "storms", (), measure)


def runs_against_usual(runs: pd.Series, day: pd.Timestamp, weeks: int = STORM_WEEKS) -> tuple[np.ndarray, np.ndarray]:
    """How far weekly crude runs fell short of the usual after a day, and that usual level, in kb/d.

    The usual level is the average of the four weeks before, moved as in the latest five years that had no storm of their own at this time of year.
    """
    v, here, moves = runs.to_numpy(dtype=float), int(runs.index.searchsorted(day)), []
    hits = [pd.Timestamp(d) for pair in STORMS.values() for d in pair]
    for k in range(1, YEARS + 4):
        at = int(runs.index.searchsorted(day - pd.DateOffset(years=k)))         # the first week after the same day of an earlier year
        if at >= 4 and all(abs((runs.index[at] - h).days) > APART for h in hits) and len(moves) < YEARS:
            moves.append(v[at : at + weeks] - v[at - 4 : at].mean())
    seen = v[here : here + weeks]
    usual = v[here - 4 : here].mean() + (np.mean(moves, axis=0)[: len(seen)] if len(moves) >= MIN_YEARS else np.zeros(len(seen)))
    return usual - seen, usual


def stocks_against_usual(stocks: pd.Series, day: pd.Timestamp, weeks: int = STORM_WEEKS) -> np.ndarray:
    """What weekly stocks did after the last report before a day, less the average change over the same weeks of the five years before, in MMbbl."""
    v, here = stocks.to_numpy(dtype=float), int(stocks.index.searchsorted(day)) - 1
    ahead = lambda at: v[at + 1 : at + 1 + weeks] - v[at]
    earlier = [int(np.abs((stocks.index - (stocks.index[here] - pd.DateOffset(years=k))).days).argmin()) for k in range(1, YEARS + 1)]
    seen = ahead(here)
    return seen - np.mean([ahead(at)[: len(seen)] for at in earlier], axis=0)


# ---------------------------------------------------------------------------
# Who takes a loss
# ---------------------------------------------------------------------------
#: Large losses of Gulf Coast refining, by the first day: the storms above, and two spells of extreme cold.
#: Source of the cold spells: BARREL's list of market events (``data/reference/events.json``).
LOSSES = {**{name: days[0] for name, days in STORMS.items()}, "the freeze of February 2021": "2021-02-15", "the cold of December 2022": "2022-12-21"}
LARGE = 10.0                        # MMbbl of fuel. A smaller loss does not stand out from the ordinary changes of two months


@dataclass(frozen=True)
class Shared:
    tanks: dict[str, float]         # episode -> share of the lost fuel that came out of Gulf Coast tanks, %. Below zero where they filled
    exports: dict[str, float]       # episode -> how many times as much exports fell as shipments to other regions, both in percent
    crude: dict[str, float]         # episode -> how far Gulf Coast crude stocks rose, as a share of the crude that was not run, %
    first: int                      # year of the first episode

    @property
    def least(self) -> float:
        return max(min(self.tanks.values()), 0.0)

    @property
    def most(self) -> float:
        return max(self.tanks.values())


def shared_losses(repo: Repo) -> Shared | None:
    """Who went without after a large loss of Gulf Coast refining: the region's own tanks, buyers abroad or other regions? None if fewer than three losses can be seen.

    Each loss counts over two months, from the month that holds most of the worst week, for gasoline, distillate and jet
    fuel together. What is lost is the difference from the projection that the baseline would have made. What the tanks
    gave is the fall in stocks beyond the usual for these months.
    """
    def measure() -> Shared | None:
        runs, end, tanks, exports, crude = repo.get("W.refinery_inputs.CRUDE.P3"), repo.latest_period("M"), {}, {}, {}
        filled = B.stock_series(repo, "CRUDE", "P3", "W")
        for name, day in LOSSES.items():
            after = runs[runs.index >= day].head(STORM_WEEKS)
            if not len(after):
                continue
            first = after.idxmin() - pd.Timedelta(days=3) + pd.offsets.MonthEnd(0)
            last = first + pd.offsets.MonthEnd(1)
            if last > end:
                continue
            read = _Months(repo, last, 12 * (YEARS + 2))
            days = pd.date_range(end=last, periods=2, freq="ME").days_in_month.to_numpy()

            def fall(*series: np.ndarray) -> tuple[float, float]:
                """How far flows fell below their projection over the two months, in MMbbl, and that projection."""
                table = np.stack(series, axis=1)
                want = project(table[:-2], np.array([1, 2]))[0]
                return float(((want - np.nan_to_num(table[-2:])) * days[:, None]).sum() / 1000), float((want * days[:, None]).sum() / 1000)

            stocks = np.stack([read.stocks(p, "P3") for p in YIELD_OF], axis=1)
            usual = _mean(np.stack([stocks[-1 - 12 * k] - stocks[-3 - 12 * k] for k in range(1, YEARS + 1)]), axis=0, least=MIN_YEARS)
            drawn, (lost, _) = float((usual - stocks[-1] + stocks[-3]).sum()), fall(*(read.line("refinery_production", p, "P3") for p in YIELD_OF))
            if lost < LARGE or not np.isfinite(drawn):
                continue
            tanks[name] = 100 * drawn / lost
            abroad, elsewhere = fall(*(read.line("exports", p, "P3") for p in YIELD_OF)), fall(*(read.movement("all", p, "P3", d) for p in YIELD_OF for d in PADDS if d != "P3"))
            if elsewhere[0] > 0 and abroad[1] > 0:
                exports[name] = abroad[0] / abroad[1] / (elsewhere[0] / elsewhere[1])
            idle = runs_against_usual(runs, pd.Timestamp(day))[0].clip(min=0).sum() * 7 / 1000
            crude[name] = 100 * max(float(stocks_against_usual(filled, pd.Timestamp(day)).max()), 0.0) / idle
        return Shared(tanks, exports, crude, int(LOSSES[next(iter(tanks))][:4])) if len(tanks) >= 3 and len(exports) >= 3 else None

    return once(repo, "shared losses", (), measure)


# ---------------------------------------------------------------------------
# How fast the market answers
# ---------------------------------------------------------------------------
PACE_FROM = 2010                    # year
PACE_MONTHS = 60                    # a market needs this many months behind it
QUIET = 0.02                        # MMbbl. Stocks that never move by more than this show no answer


@dataclass(frozen=True)
class Pace:
    """Share of a month's loss that extra supply makes up in the month after, in percent."""

    low: float                      # one market in ten was slower
    central: float                  # the median market
    high: float                     # and one in ten was faster
    markets: int
    months: int


def pace(repo: Repo) -> Pace | None:
    """How fast extra supply has answered a loss, or None if the data is too short to tell.

    For every region and fuel, one regression over all months since 2010: how much more than usual did refineries, imports and
    other regions add, and how much less was exported, in the month after stocks fell by more than usual? The supply of the
    month before is in the regression as well, so that a shock that simply goes on does not pass for an answer. Usual means
    the same month in the five years before. The pandemic is left out.
    """
    def measure() -> Pace | None:
        end = repo.latest_period("M")
        read = _Months(repo, end, 12 * (end.year - PACE_FROM + YEARS + 1) + end.month)
        dates = pd.date_range(end=end, periods=read.count, freq="ME")
        days = dates.days_in_month.to_numpy() / 1000.0
        usual = lambda x: _mean(np.stack([np.r_[np.full(12 * k, np.nan), x[: -12 * k]] for k in range(1, YEARS + 1)]), axis=0, least=MIN_YEARS)
        ordinary = (dates.year >= PACE_FROM) & ~((dates >= PANDEMIC[0]) & (dates <= PANDEMIC[1] + pd.DateOffset(months=3)))
        found, most = [], 0
        for region in PADDS:
            for product in YIELD_OF:
                lines = [sign * np.nan_to_num(read.line(line, product, region)) for line, sign in (("refinery_production", 1), ("imports", 1), ("net_receipts", 1), ("exports", -1))]
                extra = sum(lines) * days
                extra = extra - usual(extra)
                change = np.diff(read.stocks(product, region), prepend=np.nan)
                lost = usual(change) - change
                y, x = extra[1:], np.column_stack([lost[:-1], extra[:-1], np.ones(read.count - 1)])
                keep = ordinary[:-1] & np.isfinite(y) & np.isfinite(x).all(axis=1)
                if keep.sum() >= PACE_MONTHS and lost[:-1][keep].std() > QUIET:
                    found.append(100 * float(np.linalg.lstsq(x[keep], y[keep], rcond=None)[0][0]))
                    most = max(most, int(keep.sum()))
        if len(found) < 10:
            return None
        low, central, high = np.clip(np.percentile(found, (10, 50, 90)), 1.0, 95.0)
        return Pace(float(low), float(central), float(high), len(found), most)

    return once(repo, "pace", (), measure)


# ---------------------------------------------------------------------------
# When the usual help does not come
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Squeeze:
    stocks: tuple[float, float]     # East Coast distillate stocks at the end of 2021 and at their low in 2022, MMbbl
    low_date: pd.Timestamp
    imports: tuple[float, float]    # East Coast, in February and in April 2022, kb/d
    receipts: tuple[float, float]   # from the Gulf Coast
    exports: tuple[float, float]    # from the Gulf Coast to other countries


def squeeze(repo: Repo) -> Squeeze | None:
    """The spring of 2022: East Coast distillate stocks fell to a record low while every flow that could help moved the other way. None in a view from before that was public."""
    def measure() -> Squeeze | None:
        stocks = repo.series("W", "stocks_end", "DISTILLATE", "P1")["2021-12-25":"2022-07-01"]
        lines = [repo.series("M", *key) for key in (("imports", "DISTILLATE", "P1"), ("move_all", "DISTILLATE", "P1", "P3"), ("exports", "DISTILLATE", "P3"))]
        months = [pd.Timestamp("2022-02-28"), pd.Timestamp("2022-04-30")]
        if len(stocks) < 20 or any(not s.reindex(months).notna().all() for s in lines):
            return None
        bought, received, sold = (tuple(float(s[m]) for m in months) for s in lines)
        wrong_way = bought[1] < bought[0] and received[1] < received[0] and sold[1] > sold[0]
        return Squeeze((float(stocks.iloc[0]), float(stocks.min())), stocks.idxmin(), bought, received, sold) if wrong_way else None

    return once(repo, "squeeze", (), measure)


@functools.cache
def _process_names() -> dict[str, str]:
    """Names of what a refinery sells, from the process model. Some of its products are not in EIA's yields."""
    try:
        from ..refining.process import PRODUCTS as names
    except ImportError:
        return {}
    return names


def product_name(product: str) -> str:
    if product == "PROCESSING_GAIN":
        return "Processing gain"
    return PRODUCTS[product].name if product in PRODUCTS else _process_names().get(product) or product.replace("_", " ").capitalize()
