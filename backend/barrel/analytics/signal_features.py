"""Weekly measures behind every market signal.

Tightness, alerts, regimes and analogs all read the same weekly lines, built here once.
Every line follows the balance definitions in ``balances.py``:

* **Supply** is production plus imports. Gasoline production includes the ethanol blended
  in and leaves out blending components made elsewhere, so no barrel counts twice.
* **Outflow** is what left the region. For the United States it is product supplied plus
  exports. EIA publishes neither for a PADD each week, so there it is the implied net
  outflow: supply minus stock change, which equals demand plus exports minus net receipts.
* **Crude** is commercial crude, without the Strategic Petroleum Reserve (SPR). Oil released
  from the SPR reaches the commercial market, so it counts as national crude supply. A PADD
  publishes no weekly crude exports or shipments, so its supply is what arrived less what left
  unrefined: refinery runs plus stock change.

A week holds only what the report for that week contained, and seasonal statistics use only
earlier years. So a value for week *t* never depends on anything published later.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Callable, TypeVar

import numpy as np
import pandas as pd

from ..config import get_settings
from ..core.calendar import release_for
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, SUBPADDS, DataClass, find_region
from ..core.units import days_in_months
from ..store.repo import Repo, Slot
from .seasonality import MAD_TO_SIGMA, PANDEMIC, TIE_DIGITS, Spec, _positions

T = TypeVar("T")
FULL_REGIONS: tuple[str, ...] = ("US", *PADDS)
MAP_REGIONS: tuple[str, ...] = ("US", "P1", *SUBPADDS, "P2", "P3", "P4", "P5")
SIGNAL_PRODUCTS: tuple[str, ...] = (*CORE_PRODUCTS, "ULSD", "RESID")
#: EIA began weekly regional imports in May 2004. Earlier weeks add nothing the signals can use.
FIRST_WEEK = pd.Timestamp("2003-01-03")


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
PAST_VIEWS = 2              # points in time to remember besides the live dataset, at about 14 MB each. The finished answers of many more stay in ``deps.answer``
_LOCK = threading.Lock()


def cached(repo: Repo, key: tuple, build: Callable[[], T]) -> T:
    """Remember a result for one dataset and one point in time.

    Results hang on the dataset object, so a refresh drops them with the old data. The live
    dataset stays in memory, and so do the latest few points in time.
    """
    with _LOCK:
        views = repo.worked_out("signals")
        slot = views.setdefault(repo.as_of, {}).setdefault(key, Slot())
        views.move_to_end(repo.as_of)
        past = [v for v in views if v is not None]
        for old in past[: max(len(past) - PAST_VIEWS, 0)]:
            del views[old]
    return slot.get(build)


def model_dir() -> Path:
    """Where ``train_signals.py`` keeps fitted models and test results."""
    return get_settings().models_dir / "signals"


def trained() -> tuple:
    """Changes when ``train_signals.py`` writes new results, so cached answers built on old ones are dropped."""
    folder = model_dir()
    return tuple(sorted((p.name, p.stat().st_mtime) for p in folder.iterdir() if p.suffix in {".json", ".npz"})) if folder.exists() else ()


def hindsight(repo: Repo, tested_to: str | None) -> str:
    """A warning for a view of the past, because the stored tests also used the weeks that followed it."""
    if repo.as_of is None or tested_to is None or pd.Timestamp(tested_to) <= repo.latest_period("W"):
        return ""
    return f" This test uses weeks up to {day(pd.Timestamp(tested_to))}, after the date you chose."


#: What the user runs to renew what the signals have stored.
COMMAND = r".\train.ps1 -Only signals"


def training_age(repo: Repo, trained_at: str, trained_to: str, fitted: bool = True, learned_to: str | None = None) -> dict:
    """Whether a new year has data that a stored model or test has not seen, in words for the screen.

    The yearly models learn from every week up to the end of a year. So they are due again when
    the first report of a new year is out, and overdue a month later. BARREL says so and names
    the command. It never trains by itself.

    ``trained_to`` is the newest week there was. ``learned_to`` is the last one that the models
    learned from, where that is an earlier one: a regime model stops at the end of a year.
    """
    newest, last, made = repo.latest_period("W"), pd.Timestamp(trained_to), datetime.fromisoformat(trained_at).astimezone()
    used, years = pd.Timestamp(learned_to or trained_to), newest.year - last.year
    state = "up to date" if years <= 0 else "due" if years == 1 and newest.month == 1 else "overdue"
    text = f"{'Fitted' if fitted else 'Tested'} on {made.day} {made:%B %Y} with weeks up to {day(used)}. "
    if state != "up to date":
        text += (f"{newest.year} has begun, and {'the models have not learned from' if fitted else 'the test has not seen'} {'the end of ' if used.year == last.year else ''}{last.year}. " if state == "due" else
                 f"The next {'fit' if fitted else 'test'} was due in January {last.year + 1}. ") + f"Run {COMMAND}."
    elif repo.as_of is None:
        text += f"The next {'fit' if fitted else 'test'} is due in January {last.year + 1}."
    return {"fitted": fitted, "state": state, "trained_at": trained_at, "trained_to": learned_to or trained_to, "note": text.strip(), "command": COMMAND}


def percentile_of(past, value):
    """Where a value, or each of several, stands among others, 0 to 100: the share below it, with ties counted half.

    Every percentile behind the signals follows this one rule, and ``SeasonalPanel`` applies it
    to whole frames. Values are rounded first, so one score added up in two ways is still a tie.
    """
    past, value = np.round(np.asarray(past, dtype=float), TIE_DIGITS), np.round(np.asarray(value, dtype=float), TIE_DIGITS)
    past = np.sort(past[~np.isnan(past)])
    if not len(past):
        return np.full(value.shape, np.nan)[()]
    ends = np.searchsorted(past, value, side="left") + np.searchsorted(past, value, side="right")
    return np.where(np.isnan(value), np.nan, 100.0 * ends / (2 * len(past)))[()]


def rounded(values, digits: int = 1) -> list[float | None]:
    """Numbers for a chart. Missing values stay missing. Rounded in two steps, so that 76.55 gives the same on every computer."""
    return [None if v != v else round(float(v), digits) for v in np.round(np.asarray(values, dtype=float), 9)]


def day(d: pd.Timestamp) -> str:
    """A date in words, such as 5 June 2026."""
    return f"{d.day} {d:%B %Y}"


def product_name(product: str) -> str:
    """A product inside a sentence, such as distillate or ULSD."""
    short = PRODUCTS[product].short if product in PRODUCTS else product
    return short if short.isupper() else short.lower()


def place(region: str) -> str:
    """A region after the word "in", such as the Gulf Coast (PADD 3)."""
    found = find_region(region)
    if found is None:
        return region
    name = found.name.replace("Rocky Mountain (", "Rocky Mountain region (")
    return name if region in {"P1A", "CUSHING"} else f"the {name}"


# ---------------------------------------------------------------------------
# Weekly lines
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Measure:
    """What a weekly line means, for labels and for the direction that is tight."""

    id: str
    label: str
    unit: str
    note: str = ""


MEASURES: dict[str, Measure] = {
    m.id: m
    for m in [
        Measure("stocks", "Inventories", "MMbbl"),
        Measure("change_4w", "Four-week stock change", "MMbbl", "Stocks now minus stocks four weeks earlier."),
        Measure("production", "Production", "kb/d"),
        Measure("imports", "Imports", "kb/d"),
        Measure("spr_release", "Oil released from the SPR", "kb/d", "The fall in Strategic Petroleum Reserve stocks. Negative when the reserve is refilled."),
        Measure("other_arrivals", "Implied receipts and field production", "kb/d",
                "Crude from the region's own fields and from other regions, less exports and shipments to other regions. EIA does not publish it weekly, so BARREL solves for it."),
        Measure("supply", "Supply", "kb/d"),
        Measure("demand", "Implied demand", "kb/d", "EIA's product supplied. It is a balancing item, not a measurement."),
        Measure("runs", "Refinery runs", "kb/d", "Crude oil processed by refineries."),
        Measure("exports", "Exports", "kb/d"),
        Measure("outflow", "Outflow", "kb/d",
                "In a region, demand plus exports less receipts from other regions. EIA does not publish these weekly, so it is supply minus stock change. Larger receipts lower it, just as weaker demand does."),
        Measure("unexplained", "Unaccounted for", "kb/d", "The part of the stock change that EIA's reported lines do not explain. EIA publishes it as an adjustment."),
        Measure("cover", "Days of cover", "days"),
        Measure("utilization", "Refinery utilization", "%", "All refineries in the region. A regional average is not any one refinery's rate."),
    ]
}


def stock_key(product: str, region: str) -> str:
    """Crude signals use commercial stocks everywhere, including the national total."""
    return f"W.{'stocks_commercial' if product == 'CRUDE' else 'stocks_end'}.{product}.{region}"


def series_keys(product: str, region: str) -> dict[str, str | None]:
    """The published series behind each measure, or None when it is calculated from several."""
    crude, gasoline = product == "CRUDE", product == "GASOLINE"
    made = f"W.field_production.CRUDE.{region}" if crude else None if gasoline else f"W.refinery_production.{product}.{region}"
    return {
        "stocks": stock_key(product, region), "change_4w": stock_key(product, region), "production": made,
        "imports": f"W.{'commercial_imports' if crude and region != 'US' else 'imports'}.{product}.{region}",
        "demand": f"W.product_supplied.{'GASOLINE_FIN' if gasoline else product}.{region}" if region == "US" and not crude else None,
        "runs": f"W.refinery_inputs.CRUDE.{region}" if crude else None, "exports": f"W.exports.{product}.{region}" if region == "US" else None,
        "utilization": f"W.utilization.CRUDE.{region}",
    }


def weekly_index(repo: Repo) -> pd.DatetimeIndex:
    """Every Friday from the first usable week to the latest one published."""
    latest = repo.latest_period("W")
    if latest < FIRST_WEEK:
        raise LookupError(f"Market signals need weekly data from {FIRST_WEEK.year} onwards. This view ends on {day(latest)}.")
    return pd.date_range(FIRST_WEEK, latest, freq="7D", name="period")


def supported(product: str, region: str) -> bool:
    if product not in SIGNAL_PRODUCTS:
        return False
    if region in SUBPADDS:
        return product not in {"JET", "CRUDE"}
    return region in FULL_REGIONS


def lines(repo: Repo, product: str, region: str) -> pd.DataFrame:
    """Weekly lines for one product and region on an unbroken weekly index.

    Stocks are in MMbbl and flows in kb/d. A week that EIA did not report stays missing.
    """
    return cached(repo, ("lines", product, region), lambda: _lines(repo, product, region))


def _lines(repo: Repo, product: str, region: str) -> pd.DataFrame:
    index = weekly_index(repo)
    get = lambda component, p=product: _aligned(repo, f"W.{component}.{p}.{region}", index)
    stocks = _aligned(repo, stock_key(product, region), index)
    out: dict[str, np.ndarray] = {"stocks": stocks}
    if region in FULL_REGIONS:                                # below that level, EIA has no weekly flows
        change = _weekly_change(stocks) * 1000.0 / 7.0
        if product == "CRUDE":
            runs = get("refinery_inputs")
            if region == "US":
                out["production"], out["imports"], out["exports"] = get("field_production"), get("imports"), get("exports")
                out["spr_release"] = -_weekly_change(get("stocks_spr")) * 1000.0 / 7.0
                out["supply"] = out["production"] + out["imports"] + out["spr_release"]
                out["outflow"] = runs + out["exports"]
            else:
                out["imports"] = get("commercial_imports")
                out["supply"] = runs + change
                out["other_arrivals"] = out["supply"] - out["imports"]
                out["outflow"] = runs
            out["runs"] = runs
        else:
            if product == "GASOLINE":                         # finished gasoline less the components blended into it, ethanol included
                out["production"] = get("refinery_production", "GASOLINE_FIN") - get("refinery_inputs", "GASOLINE_BC")
            else:
                out["production"] = get("refinery_production")
            out["imports"] = get("imports")
            out["supply"] = out["production"] + out["imports"]
            implied = out["supply"] - change
            if region == "US" and product != "ULSD":          # EIA publishes no weekly ULSD demand
                out["demand"], out["exports"] = get("product_supplied", "GASOLINE_FIN" if product == "GASOLINE" else product), get("exports")
                # Weekly exports start in June 2010. Before that the balance gives the same total.
                reported = out["demand"] + out["exports"]
                out["outflow"] = np.where(np.isnan(reported), implied, reported)
            else:
                out["outflow"] = implied
        out["utilization"] = get("utilization", "CRUDE")
    return pd.DataFrame(out, index=index)


def _aligned(repo: Repo, key: str, index: pd.DatetimeIndex) -> np.ndarray:
    """One weekly series on the unbroken index. Weeks without a value are missing."""
    out = np.full(len(index), np.nan)
    s = repo.get(key, start=index[0])
    out[(s.index.to_numpy() - index[0].to_datetime64()) // np.timedelta64(7, "D")] = s.to_numpy()
    return out


def _weekly_change(values: np.ndarray) -> np.ndarray:
    return np.r_[np.nan, np.diff(values)]


@lru_cache(maxsize=8192)
def _published(freq: str, period: date) -> float:
    return release_for(freq, period).at.timestamp()


def receipts_12m(repo: Repo, product: str, region: str) -> pd.Series:
    """Gross receipts from other regions: the latest 12 published months, averaged, for every week.

    EIA publishes movements between regions monthly, about two months late. For each week this
    uses only the months already published when that week's report came out. Longer months
    count for more, as in the flows module: that makes it the year's barrels over its days.
    """
    return cached(repo, ("receipts", product, region), lambda: _receipts_12m(repo, product, region))


def _receipts_12m(repo: Repo, product: str, region: str) -> pd.Series:
    index = weekly_index(repo)
    parts = ("GASOLINE_FIN", "GASOLINE_BC") if product == "GASOLINE" else (product,)
    monthly = [repo.series("M", "receipts", p, region, start="2001-01-01") for p in parts]
    total = pd.concat(monthly, axis=1).sum(axis=1, min_count=1).dropna()
    return as_published(repo, year_average(total)) if len(total) >= 12 else pd.Series(np.nan, index=index)


def year_average(monthly: pd.Series) -> pd.Series:
    """Average daily rate over 12 months, weighted by the days in each month."""
    length = pd.Series(days_in_months(monthly.index), index=monthly.index)
    return (monthly * length).rolling(12).sum() / length.rolling(12).sum()


def as_published(repo: Repo, monthly: pd.Series) -> pd.Series:
    """A monthly figure for every week: the newest one that was public when that week's report came out."""
    index, monthly = weekly_index(repo), monthly.dropna()
    if monthly.empty:
        return pd.Series(np.nan, index=index)
    published = np.array([_published("M", m.date()) for m in monthly.index])
    seen = cached(repo, ("week releases",), lambda: np.array([_published("W", w.date()) for w in index]))
    at = np.searchsorted(published, seen, side="right") - 1
    return pd.Series(np.where(at >= 0, monthly.to_numpy()[np.maximum(at, 0)], np.nan), index=index)


def days(stocks: pd.Series, leaving: pd.Series) -> pd.Series:
    """How long stocks in MMbbl last while this much leaves, in kb/d, and nothing comes in. Every measure of cover in BARREL is this division."""
    return (stocks * 1000.0 / leaving).where(leaving > 0)


def cover(repo: Repo, product: str, region: str) -> pd.Series:
    """Days that stocks would last at the four-week average outflow, with nothing coming in.

    A PADD's implied net outflow already has receipts from other regions taken off, so the
    days would look far too long for a region that lives on a pipeline. Average receipts over
    the latest 12 published months are added back to give the full offtake.
    """
    data = lines(repo, product, region)
    if "outflow" not in data:
        return pd.Series(np.nan, index=data.index)
    leaving = data["outflow"].rolling(4, min_periods=4).mean()
    if region != "US" and product != "CRUDE":
        leaving = leaving + receipts_12m(repo, product, region)
    return days(data["stocks"], leaving)


def cover_class(product: str, region: str) -> DataClass:
    """Regional cover leans on older monthly receipts, so it is an estimate."""
    return DataClass.DERIVED if region == "US" or product == "CRUDE" else DataClass.ESTIMATED


# ---------------------------------------------------------------------------
# Seasonal statistics for many series at once
# ---------------------------------------------------------------------------
class SeasonalPanel:
    """The same statistics as ``seasonality.seasonal_table``, for a whole frame of weekly series.

    ``seasonal_table`` handles one series at a time and takes several milliseconds. Signals
    need more than a hundred, so this does the same arithmetic on whole arrays. A test
    checks that both give the same numbers.
    """

    def __init__(self, frame: pd.DataFrame, spec: Spec = Spec(), start: str | pd.Timestamp | None = None):
        self.frame, self.spec = frame, spec
        self.keep = np.ones(len(frame), dtype=bool) if start is None else np.asarray(frame.index >= pd.Timestamp(start))
        self.index, self.columns = frame.index[self.keep], frame.columns
        self.values = frame.to_numpy(dtype=float)[self.keep]
        source = frame.to_numpy(dtype=float).copy()
        if spec.exclude_pandemic:
            source[np.asarray((frame.index >= PANDEMIC[0]) & (frame.index <= PANDEMIC[1]))] = np.nan
        slots = _positions(frame.index, "W")
        rows, seen = slots - (int(slots.min()) - 52 * spec.years - spec.pool), ~np.isnan(source)      # with room for the earlier years of the first date
        first = np.flatnonzero(np.diff(rows, prepend=-1))              # one mean per slot, as two dates can share slot 52
        total, count = np.add.reduceat(np.where(seen, source, 0.0), first, axis=0) + 0.0, np.add.reduceat(seen, first, axis=0, dtype=float)
        self._line = np.full((int(rows[-1]) + 1, source.shape[1]), np.nan)
        with np.errstate(invalid="ignore", divide="ignore"):
            self._line[rows[first]] = np.where(count > 0, total / count, np.nan)
        self._rows = rows[self.keep]
        years = range(1, spec.years + 1)
        self._same = [52 * k for k in years]
        self._pooled = [52 * k - j for k in years for j in range(-spec.pool, spec.pool + 1)]
        self.years = sum((~np.isnan(self._line[self._rows - o])).astype(int) for o in self._same)
        self.enough = self.years >= spec.min_years

    def _wrap(self, a: np.ndarray) -> pd.DataFrame:
        return pd.DataFrame(a, index=self.index, columns=self.columns)

    def percentile(self) -> pd.DataFrame:
        """Share of comparable earlier weeks below each value, 0 to 100. Ties count half, by the rule of ``percentile_of``."""
        v, line = np.round(self.values, TIE_DIGITS), np.round(self._line, TIE_DIGITS)
        below, size = np.zeros(v.shape), np.zeros(v.shape)
        for offset in self._pooled:
            past = line[self._rows - offset]
            with np.errstate(invalid="ignore"):
                below += (past < v) + 0.5 * (past == v)
            size += ~np.isnan(past)
        ok = self.enough & (size > 0) & ~np.isnan(v)
        return self._wrap(np.where(ok, 100.0 * below / np.maximum(size, 1), np.nan))

    def average(self) -> pd.DataFrame:
        """Mean of the same week in earlier years."""
        past = np.stack([self._line[self._rows - o] for o in self._same])
        n = np.sum(~np.isnan(past), axis=0)
        return self._wrap(np.where(self.enough, np.nansum(past, axis=0) / np.maximum(n, 1), np.nan))

    def robust(self, block: int = 24) -> dict[str, pd.DataFrame]:
        """Median, robust z-score, and the lowest and highest comparable value, from pooled earlier weeks."""
        out = {name: np.full(self.values.shape, np.nan) for name in ("median", "z", "low", "high")}
        near = self._rows[:, None] - np.array(self._pooled)
        for a in range(0, self.values.shape[1], block):        # in blocks, to keep memory low
            part = slice(a, a + block)
            past = np.take(self._line[:, part].T, near, axis=1)        # series by series, so that the values to sort lie side by side
            past.sort(axis=-1)
            ok, v = self.enough[:, part].T, self.values[:, part].T
            n = past.shape[-1] - np.isnan(past).sum(axis=-1)
            median, low, high = _middle(past, n), past[..., 0].copy(), np.take_along_axis(past, np.maximum(n - 1, 0)[..., None], axis=-1)[..., 0]
            past -= median[..., None]
            spread = _middle_distance(np.abs(past, out=past), n) * MAD_TO_SIGMA
            with np.errstate(invalid="ignore", divide="ignore"):
                out["z"][:, part] = np.where(ok & (spread > 0), (v - median) / spread, np.nan).T
            for name, found in (("median", median), ("low", low), ("high", high)):
                out[name][:, part] = np.where(ok, found, np.nan).T
        return {name: self._wrap(a) for name, a in out.items()}


def _middle(ordered: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Median along the last axis of sorted values, where the ``n`` real values come before the missing ones."""
    pick = lambda i: np.take_along_axis(ordered, np.maximum(i, 0)[..., None], axis=-1)[..., 0]
    return np.where(n > 0, 0.5 * (pick((n - 1) // 2) + pick(n // 2)), np.nan)


def _middle_distance(away: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Median of the distances between sorted values and their median.

    Along sorted values the distances fall and then rise, so the nearest half of them stands side by side. Of all such runs,
    the one whose farther end is nearest ends at the median distance. This is much faster than to sort the distances again.
    """
    half = away.shape[-1] // 2
    out = np.maximum(away[..., : half + 1], away[..., half:]).min(axis=-1) if away.shape[-1] % 2 else np.empty(n.shape)
    rest = n < away.shape[-1] if away.shape[-1] % 2 else np.ones(n.shape, dtype=bool)          # a week is missing, or their number is even
    out[rest] = _middle(np.sort(away[rest], axis=-1), n[rest])
    return out
