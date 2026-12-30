"""Point-in-time features for weekly targets. The forecasts and the nowcast both use this module.

How to use it
-------------
    fb = FeatureBuilder(repo)                        # one for each dataset or point-in-time view
    d = fb.build(target, horizon)                    # a forecast made when a weekly report comes out
    d = fb.build(target, 1, known_by=fb.eve())       # a nowcast made just before the next report

``target`` is a :class:`~barrel.forecasting.targets.Target`. The result is a :class:`Design`
with one row for each origin week (the last week covered by the newest report):

    d.X              features. The columns are always the names in ``FEATURES``, in that order.
                     NaN means the input did not exist yet or does not apply to this target.
    d.anchor         where the move starts: the last value for stocks, production, crude runs
                     and utilization, and the last four-week average for demand and trade,
                     which jump about from week to week
    d.scale          size of a typical weekly surprise at that time, in the target's own unit
    d.y              the outcome as a move: (actual - anchor) / scale. NaN until published, and
                     NaN if the outcome was already public when the forecast would be made. That
                     happens when EIA is late and publishes two weeks together, as in June 2022.
    d.actual         the outcome in the target's own unit
    d.known_by       when the forecast is made
    d.outcome_known  when the outcome is published. A model fitted at time t may use only the
                     rows with ``outcome_known <= t``. ``d.trainable(t)`` returns that mask.
    d.to_level(p)    turns a predicted move back into a level

What each input may know
------------------------
* **Weekly EIA data** up to the origin week. All of it comes out in the same report.
* **Spot prices** up to the last day whose release time is not after ``known_by``.
* **Degree days** whose ``known_at`` is not after ``known_by``. Days that have not been
  published count as normal. The outcome is never used, and neither is a later weather forecast.
* **Normals** use earlier years only: the previous five for EIA data, and all years since
  1991 before the year in question for degree days. The weather source turned colder in 2020 and
  2022. The normal follows that as far as it could be known by then (``connectors/weather``).

A time in ``known_by`` that is earlier than the report itself counts as the time of the report.

``eve()`` gives the moment just before the next report. By then the whole target week's
weather is public, and so are most of its prices, which is why a nowcast can beat a
one-week forecast. Pass your own times to ``known_by`` for any other moment.

Two limits. EIA's past vintages are not available, so history is today's revised data with
the original release times. The weather columns are empty if the ``degree_days`` table does
not exist, and every model works without them.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from functools import cached_property
from typing import Iterable

import numpy as np
import pandas as pd

from ..core.calendar import EASTERN, federal_holidays, release_for, season_week
from ..core.normals import FIRST_YEARS, by_year, day_of_year
from ..store.repo import Repo
from . import worked_out
from .targets import Target

GRID_START = pd.Timestamp("1990-01-05")     # first Friday with stocks for every PADD
YEARS = 5                                   # years in a seasonal normal, as traders use
MIN_YEARS = 3
#: Stands on the card of every model that learned with weather normals that follow the change at the source. The models before 30 December 2026 did not.
WEATHER_NORMAL = "as known at the time"
SCALE_WEEKS = 156                           # window for the size of a typical surprise
SLOTS = 52
WEEK = pd.Timedelta(days=7)
#: One week of these says little, so their moves start from the four-week average.
NOISY = {"product_supplied", "imports", "exports"}
#: Heating oil is a Northeast fuel, so national distillate is compared with East Coast weather.
WEATHER_REGION = {("DISTILLATE", "US"): "P1"}

#: Feature name -> (words for the screen, group). Order is the column order of ``Design.X``.
FEATURES: dict[str, tuple[str, str]] = {
    "normal_move": ("Average move over these weeks in the last five years", "season"),
    "median_move": ("Middle of the last five years' moves over these weeks", "season"),
    "last_year_move": ("Move over these weeks last year", "season"),
    "season_s1": ("Time of year", "season"), "season_c1": ("Time of year", "season"),
    "season_s2": ("Time of year", "season"), "season_c2": ("Time of year", "season"),
    "season_s3": ("Time of year", "season"), "season_c3": ("Time of year", "season"),
    "holidays": ("Public holidays in the weeks ahead, against normal", "season"),
    "holiday_last_week": ("Public holiday in the last reported week", "season"),
    "level_vs_normal": ("Level against its five-year average", "level"),
    "level_vs_year": ("Level against its last 52 weeks", "level"),
    "level_vs_last_year": ("Level against a year ago", "level"),
    "move_1w": ("Last week's move, against normal", "momentum"),
    "move_1w_lag1": ("Move one week earlier, against normal", "momentum"),
    "move_1w_lag2": ("Move two weeks earlier, against normal", "momentum"),
    "move_1w_lag3": ("Move three weeks earlier, against normal", "momentum"),
    "move_4w": ("Move over four weeks, against normal", "momentum"),
    "move_13w": ("Move over 13 weeks, against normal", "momentum"),
    "production": ("Production of the product here, against normal", "flows"),
    "production_last": ("Production last week against its four-week average", "flows"),
    "imports": ("Imports here, against normal", "flows"),
    "imports_last": ("Imports last week against their four-week average", "flows"),
    "runs": ("Crude runs here, against normal", "flows"),
    "runs_last": ("Crude runs last week against their four-week average", "flows"),
    "outflow": ("Implied outflow from the region, against normal", "flows"),
    "outflow_last": ("Implied outflow last week against its four-week average", "flows"),
    "us_demand": ("US implied demand, against normal", "flows"),
    "us_demand_last": ("US implied demand last week against its four-week average", "flows"),
    "us_exports": ("US exports, against normal", "flows"),
    "us_exports_last": ("US exports last week against their four-week average", "flows"),
    "us_stocks": ("US stocks of the product, against normal", "stocks"),
    "gulf_stocks": ("Gulf Coast stocks of the product, against normal", "stocks"),
    "east_stocks": ("East Coast stocks of the product, against normal", "stocks"),
    "margin": ("Refining margin, against its last year", "prices"),
    "east_gulf": ("New York price over the Gulf Coast price, against its last year", "prices"),
    "brent_wti": ("Brent price over WTI, against its last year", "prices"),
    "price_trend": ("Price change over the last four weeks", "prices"),
    "heat_last_week": ("Heating demand last week, against normal", "weather"),
    "heat_last_4w": ("Heating demand over four weeks, against normal", "weather"),
    "cool_last_4w": ("Cooling demand over four weeks, against normal", "weather"),
    "heat_known": ("Heating demand already seen in the weeks ahead, against normal", "weather"),
    "cool_known": ("Cooling demand already seen in the weeks ahead, against normal", "weather"),
    "heat_season": ("Normal heating demand ahead against the last four weeks", "weather"),
    "cool_season": ("Normal cooling demand ahead against the last four weeks", "weather"),
}
#: Spot prices behind the price features: Gulf Coast, New York Harbor.
_SPOT = {
    "GASOLINE": ("D.price_spot.GASOLINE_CONV.USGC", "D.price_spot.GASOLINE_CONV.NYH"),
    "DISTILLATE": ("D.price_spot.ULSD.USGC", "D.price_spot.ULSD.NYH"),
    "JET": ("D.price_spot.JET.USGC", None),
}
_WTI, _BRENT = "D.price_spot.WTI.Cushing, OK", "D.price_spot.BRENT.Europe"


@dataclass
class Design:
    """Inputs and outcomes for one target and horizon. Rows are origin weeks."""

    target: Target
    horizon: int
    X: pd.DataFrame
    y: pd.Series
    anchor: pd.Series
    scale: pd.Series
    actual: pd.Series
    last: pd.Series                 # last published value, which differs from the anchor for noisy flows
    normal_now: pd.Series           # five-year average level for the origin week
    normal_level: pd.Series         # five-year average level for the target week
    known_by: pd.DatetimeIndex
    outcome_known: pd.DatetimeIndex
    results: worked_out.Results | None = None       # only in the public edition, which has no prices: what the models said with them

    @property
    def weeks(self) -> pd.DatetimeIndex:
        return self.X.index

    @property
    def target_weeks(self) -> pd.DatetimeIndex:
        return self.X.index + self.horizon * WEEK

    def trainable(self, at: pd.Timestamp) -> np.ndarray:
        """Rows whose outcome was already public at ``at`` and whose inputs are usable."""
        return np.asarray(self.outcome_known <= at) & self.y.notna().to_numpy() & self.scale.notna().to_numpy()

    def to_level(self, move: np.ndarray) -> np.ndarray:
        return self.anchor.to_numpy() + self.scale.to_numpy() * np.asarray(move, dtype=float)


class FeatureBuilder:
    """Builds :class:`Design` objects from one dataset. Series are read once and kept."""

    def __init__(self, repo: Repo, weather_normal: str | None = WEATHER_NORMAL):
        """``weather_normal`` comes from a model card, for a model that needs the inputs it learned with."""
        if repo.reference_set:
            raise LookupError("BARREL shows its small reference set. Models need the full data, so run refresh.ps1 first.")
        self.repo, self.weather_normal = repo, weather_normal
        self.weeks = pd.date_range(GRID_START, repo.latest_period("W"), freq="7D", name="period")       # "W-FRI" gives the same Fridays, and takes 0.1 seconds
        self.results = worked_out.of(repo)
        self._cache: dict = {}

    # -- time --------------------------------------------------------------
    @cached_property
    def releases(self) -> pd.DatetimeIndex:
        """When the report for each origin week came out."""
        return _release_times("W", self.weeks)

    def eve(self, before: pd.Timedelta = pd.Timedelta(hours=1)) -> pd.DatetimeIndex:
        """Just before the *next* report, for each origin week. This is when a nowcast is made."""
        return _release_times("W", self.weeks + WEEK) - before

    def _slot(self, weeks_ahead: int) -> np.ndarray:
        """Seasonal position of the week ``weeks_ahead`` after each origin, on a calendar with 52 slots a year."""
        return self._keep(("slot", weeks_ahead), lambda: _position(self.weeks + weeks_ahead * WEEK))

    def _keep(self, key, make):
        if key not in self._cache:
            self._cache[key] = make()
        return self._cache[key]

    # -- weekly series -------------------------------------------------------
    def grid(self, key: str) -> np.ndarray:
        """A weekly series on the full calendar. Missing weeks stay missing."""
        return self._keep(("grid", key), lambda: self.repo.get(key).reindex(self.weeks).to_numpy(dtype=float))

    def _line(self, name, values: np.ndarray) -> tuple[int, np.ndarray]:
        """Values by seasonal slot. Two Fridays can share the last slot of a year, and their mean stands for it."""
        def make():
            slot = self._slot(0)
            lo, ok = int(slot[0]), ~np.isnan(values)
            size = int(slot[-1]) - lo + 1
            total = np.bincount(slot[ok] - lo, weights=values[ok], minlength=size)
            count = np.bincount(slot[ok] - lo, minlength=size)
            return lo, np.where(count > 0, total / np.maximum(count, 1), np.nan)
        return self._keep(("line", name), make)

    def _earlier(self, name, values: np.ndarray, weeks_ahead: int = 0) -> np.ndarray:
        """The same point in the season in each of the previous five years. One column for each year, newest first."""
        lo, line = self._line(name, values)
        at = self._slot(weeks_ahead)[:, None] - SLOTS * np.arange(1, YEARS + 1)[None, :] - lo
        return np.where((at >= 0) & (at < len(line)), line[np.clip(at, 0, len(line) - 1)], np.nan)

    def _surprise_scale(self, name, values: np.ndarray, anchor: np.ndarray) -> np.ndarray:
        """Size of a typical one-week surprise over the last three years, robust to a few extreme weeks."""
        def make():
            surprise = pd.Series(np.abs(values - _lag(anchor, 1)))
            rolling = surprise.rolling(SCALE_WEEKS, min_periods=SLOTS)
            typical = (1.4826 * rolling.median()).to_numpy()
            spread = (1.2533 * rolling.mean()).to_numpy()
            level = pd.Series(np.abs(values)).rolling(SCALE_WEEKS, min_periods=SLOTS).mean().to_numpy()
            floor = np.maximum(0.25 * spread, 0.002 * level)       # keeps a series that is often zero from having no scale
            out = np.fmax(typical, floor)
            return np.where(out > 0, out, np.nan)
        return self._keep(("scale", name), make)

    def anomaly(self, name, values: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """A flow's four-week average against its five-year normal, and last week against that average. Both in typical surprises."""
        def make():
            avg4 = _mean(values, 4)
            scale = self._surprise_scale(name, values, avg4)
            return (avg4 - _nanmean(self._earlier((name, "avg4"), avg4))) / scale, (values - avg4) / scale
        return self._keep(("anomaly", name), make)

    def _stock_anomaly(self, product: str, region: str) -> np.ndarray:
        """Stocks against the five-year average, in typical weekly moves."""
        def make():
            values = self.grid(_stock_key(product, region))
            return (values - _nanmean(self._earlier(("stock", product, region), values))) / self._surprise_scale(("stock", product, region), values, values)
        return self._keep(("stock anomaly", product, region), make)

    def _flows(self, product: str, region: str) -> dict[str, np.ndarray]:
        """Weekly flows that move stocks of this product in this region, in kb/d."""
        if product == "CRUDE":
            out = {"production": self.grid("W.field_production.CRUDE.US") if region == "US" else np.full(len(self.weeks), np.nan),
                   "imports": self.grid(f"W.{'imports' if region == 'US' else 'commercial_imports'}.CRUDE.{region}")}
        elif product == "GASOLINE":
            # Blending components used are taken off, so that no barrel is counted twice.
            out = {"production": self.grid(f"W.refinery_production.GASOLINE_FIN.{region}") - self.grid(f"W.refinery_inputs.GASOLINE_BC.{region}"),
                   "imports": self.grid(f"W.imports.GASOLINE.{region}")}
        else:
            out = {"production": self.grid(f"W.refinery_production.{product}.{region}"), "imports": self.grid(f"W.imports.{product}.{region}")}
        stocks = self.grid(_stock_key(product, region))
        change = (stocks - _lag(stocks, 1)) * 1000 / 7
        runs = self.grid(f"W.refinery_inputs.CRUDE.{region}")
        # Demand plus exports minus net receipts. For crude, the supply that did not come from imports.
        out["outflow"] = runs + change - out["imports"] if product == "CRUDE" else out["production"] + out["imports"] - change
        out["runs"] = runs
        demand = {"CRUDE": "W.refinery_inputs.CRUDE.US", "GASOLINE": "W.product_supplied.GASOLINE_FIN.US"}.get(product, f"W.product_supplied.{product}.US")
        out["us_demand"], out["us_exports"] = self.grid(demand), self.grid(f"W.exports.{product}.US")
        return out

    # -- prices ----------------------------------------------------------------
    def _price_signal(self, name: str, known_by: pd.DatetimeIndex, make_series, change: bool = False) -> np.ndarray:
        """Last five known days against the previous year (or against four weeks earlier), in standard deviations."""
        def make():
            s = make_series().dropna()
            s = s[s.index >= GRID_START]
            if len(s) < 300:
                return pd.DatetimeIndex([], tz="UTC"), np.array([])
            now = s.rolling(5).mean()
            spread = s.rolling(252, min_periods=200).std()
            z = (now - now.shift(20)) / spread if change else (now - s.rolling(252, min_periods=200).mean()) / spread
            return _release_times("D", s.index), z.to_numpy()
        released, z = self._keep(("price", name), make)
        if not len(z):
            return np.full(len(known_by), np.nan)
        at = released.searchsorted(known_by, side="right") - 1
        return np.where(at >= 0, z[np.maximum(at, 0)], np.nan)

    def _prices(self, product: str, known_by: pd.DatetimeIndex) -> dict[str, np.ndarray]:
        get = self.repo.get
        out = {"brent_wti": self._price_signal("brent_wti", known_by, lambda: get(_BRENT) - get(_WTI))}
        if product == "CRUDE":
            # Two barrels of gasoline and one of diesel from three of crude: what a refiner earns by running more.
            crack = lambda: (2 * get(_SPOT["GASOLINE"][0]) + get(_SPOT["DISTILLATE"][0])) / 3 * 42 - get(_WTI)
            out["margin"] = self._price_signal("crude margin", known_by, crack)
            out["price_trend"] = self._price_signal("crude trend", known_by, lambda: get(_WTI), change=True)
            return out
        gulf, east = _SPOT[product]
        out["margin"] = self._price_signal(f"{product} margin", known_by, lambda: get(gulf) * 42 - get(_WTI))
        out["price_trend"] = self._price_signal(f"{product} trend", known_by, lambda: get(gulf), change=True)
        if east:
            out["east_gulf"] = self._price_signal(f"{product} east gulf", known_by, lambda: get(east) - get(gulf))
        return out

    # -- weather ---------------------------------------------------------------
    @cached_property
    def _degree_days(self) -> pd.DataFrame | None:
        """Observed days. This takes 10 MB, so everybody shares the copy that the dataset keeps. Leave out the days that are not ``complete``."""
        return read_optional(self.repo, "degree_days", freq=["D"], basis=["observed"])

    @property
    def has_weather(self) -> bool:
        return self._degree_days is not None and len(self._degree_days) > 0

    def _weather_region(self, region: str) -> dict | None:
        """Daily departures from normal as running totals, when each day became public, and the normals of each year."""
        def make():
            rows = self._degree_days[(self._degree_days["region"] == region) & self._degree_days["complete"]].sort_values("period")
            if rows.empty:
                return None
            days = pd.date_range(rows["period"].iloc[0], rows["period"].iloc[-1], freq="D")
            rows = rows.set_index("period").reindex(days)
            known = pd.DatetimeIndex(rows["known_at"]).as_unit("ns").asi8.astype(float)
            known[rows["known_at"].isna().to_numpy()] = 0.0
            out = {"first": days[0], "known": np.maximum.accumulate(known)}         # a day counts once every day before it is public too
            for kind in ("hdd", "cdd"):
                values = rows[kind].to_numpy(dtype=float)
                normals = by_year(days, values)
                follows = self.weather_normal and f"{kind}_normal_then" in rows              # an older dataset does not have it
                usual = rows[f"{kind}_normal_then"].to_numpy(dtype=float) if follows else normals[days.year.to_numpy() - days[0].year, day_of_year(days)]
                out[kind] = np.r_[0.0, np.cumsum(np.nan_to_num(values - usual))]
                out[f"{kind}_normals"] = np.cumsum(np.tile(normals, 4), axis=1)      # four copies of the year, so a window can cross its ends
            return out
        return self._keep(("weather", region), make) if self.has_weather else None

    def _weather(self, product: str, region: str, horizon: int, is_stock: bool, known_by: pd.DatetimeIndex) -> dict[str, np.ndarray]:
        w = self._weather_region(WEATHER_REGION.get((product, region), region))
        if w is None:
            return {}
        origin = (self.weeks - w["first"]).days.to_numpy()                      # row of the origin Friday
        seen = np.searchsorted(w["known"], known_by.as_unit("ns").asi8.astype(float), side="right") - 1    # last public day
        start = origin if is_stock else origin + 7 * (horizon - 1)               # the target window starts the day after this
        end = origin + 7 * horizon
        year, doy = self.weeks.year.to_numpy() - w["first"].year, day_of_year(self.weeks) + 365
        usable = year >= FIRST_YEARS
        out = {}
        for kind, word in (("hdd", "heat"), ("cdd", "cool")):
            run, normals = w[kind], w[f"{kind}_normals"][np.clip(year, 0, len(w[f"{kind}_normals"]) - 1)]
            def departed(after: np.ndarray, upto: np.ndarray) -> np.ndarray:
                """Total departure from normal over the public days of a window."""
                a, b = np.clip(after + 1, 0, len(run) - 1), np.clip(np.minimum(upto, seen) + 1, 0, len(run) - 1)
                return np.where(b >= a, run[b] - run[a], 0.0)
            def normal(after: np.ndarray, upto: np.ndarray) -> np.ndarray:
                """Average normal over a window, from the years before the origin's year."""
                rows = np.arange(len(doy))
                return (normals[rows, doy + upto] - normals[rows, doy + after]) / (upto - after)
            values = {"last_week": departed(origin - 7, origin), "last_4w": departed(origin - 28, origin), "known": departed(start, end),
                      "season": normal(start - origin, end - origin) - normal(np.full(len(doy), -28), np.zeros(len(doy), dtype=int))}
            out |= {f"{word}_{k}": np.where(usable, v, np.nan) for k, v in values.items() if f"{word}_{k}" in FEATURES}
        return out

    # -- calendar ----------------------------------------------------------------
    @cached_property
    def _holiday_weeks(self) -> tuple[pd.Timestamp, np.ndarray]:
        """Running count of federal holidays by week, from well before the first origin to a year after the last."""
        first = self.weeks[0] - 260 * WEEK
        weeks = pd.date_range(first, self.weeks[-1] + 60 * WEEK, freq="7D")
        days = pd.DatetimeIndex(sorted(d for y in range(first.year, weeks[-1].year + 1) for d in federal_holidays(y)))
        ends = days + pd.to_timedelta((4 - days.weekday) % 7, unit="D")
        count = np.bincount(np.clip((ends - first).days // 7, 0, len(weeks) - 1), minlength=len(weeks))
        return first, np.r_[0, np.cumsum(count)]

    def _holidays(self, start: int, end: int) -> np.ndarray:
        """Holidays in weeks ``start`` to ``end`` after each origin (1 is the next week)."""
        first, run = self._holiday_weeks
        at = ((self.weeks - first).days // 7).to_numpy()
        return (run[at + end + 1] - run[at + start]).astype(float)

    # -- putting it together --------------------------------------------------------
    def build(self, target: Target, horizon: int, known_by: pd.DatetimeIndex | None = None) -> Design:
        """Features and outcomes for every origin week. See the note at the top of this module."""
        known_by = self.releases if known_by is None else known_by
        if len(known_by) != len(self.weeks):
            raise ValueError("Give one time for each origin week.")
        if self.repo.as_of is not None:                                 # never see past the point in time we are in
            known_by = known_by.where(known_by <= self.repo.as_of, pd.Timestamp(self.repo.as_of).tz_convert("UTC"))
        known_by = known_by.where(known_by >= self.releases, self.releases)
        outcome_known = _release_times("W", self.weeks + horizon * WEEK)
        values = self.grid(target.key)
        noisy = target.measure in NOISY
        anchor = _mean(values, 4) if noisy else values
        scale = self._surprise_scale(("anchor", target.key), values, anchor)
        actual = _ahead(values, horizon)
        f: dict[str, np.ndarray] = {}

        ends, starts = self._earlier(target.key, values, horizon), self._earlier((target.key, "anchor"), anchor)
        moves = ends - starts
        f["normal_move"], f["median_move"], f["last_year_move"] = _nanmean(moves) / scale, _nanmedian(moves) / scale, moves[:, 0] / scale
        day = (self.weeks + horizon * WEEK).dayofyear.to_numpy() * 2 * np.pi / 365.25
        for k in (1, 2, 3):
            f[f"season_s{k}"], f[f"season_c{k}"] = np.sin(k * day), np.cos(k * day)
        first_week = 1 if target.is_stock else horizon
        ahead = self._holidays(first_week, horizon)
        lo, line = self._line(("holidays", first_week, horizon), ahead)
        at = self._slot(0)[:, None] - SLOTS * np.arange(1, YEARS + 1)[None, :] - lo
        f["holidays"] = ahead - _nanmean(np.where(at >= 0, line[np.maximum(at, 0)], np.nan))
        f["holiday_last_week"] = self._holidays(0, 0)

        f["level_vs_normal"] = (anchor - _nanmean(starts)) / scale
        f["level_vs_year"] = (anchor - _mean(values, 52)) / scale
        f["level_vs_last_year"] = (anchor - starts[:, 0]) / scale
        if noisy:
            f["move_1w"] = (values - anchor) / scale                     # last week against the four-week average
            f["move_4w"], f["move_13w"] = (anchor - _lag(anchor, 4)) / scale, (anchor - _mean(values, 13)) / scale
            for n in (1, 2, 3):
                f[f"move_1w_lag{n}"] = (_lag(values, n) - anchor) / scale
        else:
            def back(n: int) -> np.ndarray:
                move = values - _lag(values, n)
                return (move - _nanmean(self._earlier((target.key, "move", n), move))) / scale
            f["move_1w"], f["move_4w"], f["move_13w"] = back(1), back(4), back(13)
            for n in (1, 2, 3):
                f[f"move_1w_lag{n}"] = _lag(f["move_1w"], n)

        product, region = target.product, target.region
        for name, series in self._flows(product, region).items():
            f[name], f[f"{name}_last"] = self.anomaly((name, product, region), series)
        for name, where in (("us_stocks", "US"), ("gulf_stocks", "P3"), ("east_stocks", "P1")):
            f[name] = self._stock_anomaly(product, where)
        f |= self._prices(product, known_by)
        f |= self._weather(product, region, horizon, target.is_stock, known_by)

        nothing = np.full(len(self.weeks), np.nan)
        X = pd.DataFrame({name: f.get(name, nothing) for name in FEATURES}, index=self.weeks).astype("float32")
        X = X.where(np.isfinite(X))
        s = lambda a: pd.Series(a, index=self.weeks)
        y = np.where(np.asarray(outcome_known > known_by), (actual - anchor) / scale, np.nan)
        return Design(target, horizon, X, s(y), s(anchor), s(scale), s(actual), s(values),
                      s(_nanmean(self._earlier(target.key, values))), s(_nanmean(ends)), known_by, outcome_known, self.results)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def read_optional(repo: Repo, table: str, **only: Iterable[str]) -> pd.DataFrame | None:
    """A whole table, or None if this dataset does not have it. ``only`` is the same as in ``Repo.table``."""
    try:
        return repo.table(table, **only)
    except (FileNotFoundError, KeyError):
        return None


def _stock_key(product: str, region: str) -> str:
    return f"W.{'stocks_commercial' if product == 'CRUDE' else 'stocks_end'}.{product}.{region}"


_RELEASES: dict[tuple[str, pd.Timestamp], pd.Timestamp] = {}


def _release_times(freq: str, periods: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Public release time of each period, in UTC."""
    if freq == "D":
        return _daily_release_times(periods)
    out = []
    for p in periods:
        if (freq, p) not in _RELEASES:
            _RELEASES[freq, p] = pd.Timestamp(release_for(freq, p.date()).at).tz_convert("UTC")
        out.append(_RELEASES[freq, p])
    return pd.DatetimeIndex(out)


def release_fingerprint(weeks: pd.DatetimeIndex) -> str:
    """Changes when the calendar gives any of these reports another release time. What each forecast could know depends on them."""
    return f"{zlib.crc32(_release_times('W', weeks).asi8.tobytes()):08x}"


def _daily_release_times(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The rule in ``release_for`` for daily prices, worked out for thousands of days at once: the third business day, 13:00 Eastern."""
    holidays = [d for y in range(days[0].year, days[-1].year + 2) for d in federal_holidays(y)]
    out = np.busday_offset(days.to_numpy().astype("datetime64[D]"), 3, roll="backward", holidays=np.array(holidays, dtype="datetime64[D]"))
    return (pd.DatetimeIndex(out).as_unit("ns") + pd.Timedelta(hours=13)).tz_localize(EASTERN).tz_convert("UTC")


def _position(weeks: pd.DatetimeIndex) -> np.ndarray:
    """Slot on a continuous calendar of 52 weeks a year. The same rule as the seasonal charts."""
    return weeks.year.to_numpy() * SLOTS + season_week(weeks) - 1


def _lag(a: np.ndarray, n: int) -> np.ndarray:
    return np.r_[np.full(n, np.nan), a[:-n]] if n else a


def _ahead(a: np.ndarray, n: int) -> np.ndarray:
    return np.r_[a[n:], np.full(n, np.nan)] if n else a


def _mean(a: np.ndarray, n: int) -> np.ndarray:
    """Average of the last ``n`` weeks. Missing if any of them is missing."""
    return pd.Series(a).rolling(n, min_periods=n).mean().to_numpy()


def _nanmean(a: np.ndarray, needed: int = MIN_YEARS) -> np.ndarray:
    """Row average that ignores missing years, or NaN if too few are present."""
    count = np.sum(~np.isnan(a), axis=1)
    return np.where(count >= needed, np.nansum(a, axis=1) / np.maximum(count, 1), np.nan)


def _nanmedian(a: np.ndarray, needed: int = MIN_YEARS) -> np.ndarray:
    ordered, count = np.sort(a, axis=1), np.sum(~np.isnan(a), axis=1)
    rows = np.arange(len(a))
    mid = (ordered[rows, np.maximum((count - 1) // 2, 0)] + ordered[rows, np.minimum(count // 2, a.shape[1] - 1)]) / 2
    return np.where(count >= needed, mid, np.nan)
